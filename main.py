import datetime
import json
import math
import sqlite3
import time

import ollama
import pandas
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By

from config import (
    DATABASE_PATH,
    PRODUCTS_TABLE,
    CLASSIFICATIONS_TABLE,
    CONSTANTS,
    DIET_CRITERIA,
    DISALLOWED_KEYWORDS,
    NON_DAIRY_KEYWORDS,
    ALLOWED_KEYWORDS,
    ALDI_CATEGORIES,
)
import ops_db as dbController
from scrapers import aldi


def localClassifyProduct(productInfo):
    nameLower = productInfo["name"].lower()
    brandLower = productInfo["brand"].lower()

    # 1. Check exclusions (red meat, pork, seafood, sweets, junk food, alcohol, etc.)
    for kw in DISALLOWED_KEYWORDS:
        if kw in nameLower or kw in brandLower:
            # Skip if it is clearly a meat substitute / veggie option
            if any(
                veg in nameLower
                for veg in ["vegan", "vegetarian", "meat-free", "plant-based"]
            ):
                continue
            return {
                "isGoodForDiet": False,
                "reason": f"Disallowed category (red meat, pork, seafood, sweets, or alcohol: '{kw}')",
                "suggestedUse": "Avoid",
            }

    # 2. Check inclusions (chicken, eggs, dairy, protein, oats, beans, veggies, fruits, nuts)
    for kw in ALLOWED_KEYWORDS:
        if kw in nameLower or kw in brandLower:
            # For mandatory dairy milk, we can return the resolved dict immediately
            if kw == "milk" and not any(nd in nameLower for nd in NON_DAIRY_KEYWORDS):
                return {
                    "isGoodForDiet": True,
                    "reason": "Mandatory dairy milk (Hindu Diet)",
                    "suggestedUse": "Consume daily as mandatory item",
                }

            # For other allowed items, mark as True but leave reason/suggestedUse for the LLM to populate
            return {"isGoodForDiet": True, "reason": None, "suggestedUse": None}

    # 3. Fallback: If it matches nothing in allowed, default to False
    return {
        "isGoodForDiet": False,
        "reason": "Not a primary target food for lean/high-protein student diet",
        "suggestedUse": "Avoid",
    }


def limitWords(text, maxWords):
    if not text:
        return ""
    words = text.split()
    if len(words) > maxWords:
        return " ".join(words[:maxWords])
    return text


def runOllamaModelForResponseBatch(productsBatch):
    LLM = CONSTANTS["LLM"]

    promptItems = []
    for idx, p in enumerate(productsBatch):
        promptItems.append(
            {
                "id": idx,
                "brand": p["brand"],
                "name": p["name"],
                "price": p["price"],
                "category": p["category"],
            }
        )

    fullPrompt = f"""
    You are given a list of products that have already been selected as good/acceptable for a lean, high-protein diet plan.
    For each product, generate a professional explanation of why it fits this diet, and a recommended intake/usage suggestion.
    
    Diet plan criteria:
    {DIET_CRITERIA}
    
    Products list:
    {json.dumps(promptItems, indent=2)}
    
    Respond STRICTLY in JSON format as an array of objects matching each product by its "id".
    Each object must have the following keys:
    "id" (integer)
    "reason" (string, max 20 words)
    "suggestedUse" (string, max 10 words)
    """

    resultsById = {}
    try:
        modelResponse = ollama.generate(
            model=LLM["MODEL"],
            prompt=fullPrompt,
            format="json",
            options={"num_ctx": 4096, "num_thread": 4},
            keep_alive="10s",
        )
        responseText = modelResponse.get("response", "")
        if not responseText:
            return resultsById

        parsedResults = json.loads(responseText)

        # Helper to extract from list
        def parseList(lst):
            for res in lst:
                if isinstance(res, dict) and "id" in res:
                    try:
                        resultsById[int(res["id"])] = res
                    except (ValueError, TypeError):
                        continue

        if isinstance(parsedResults, list):
            parseList(parsedResults)
        elif isinstance(parsedResults, dict):
            # Check if it's a wrapper like {"results": [...]} or {"products": [...]}
            foundList = False
            for val in parsedResults.values():
                if isinstance(val, list):
                    parseList(val)
                    foundList = True
                    break

            if not foundList:
                # Check if it's a map of IDs: {"0": {...}, "1": {...}}
                for key, val in parsedResults.items():
                    if isinstance(val, dict):
                        try:
                            resultsById[int(key)] = val
                        except (ValueError, TypeError):
                            if "id" in val:
                                try:
                                    resultsById[int(val["id"])] = val
                                except (ValueError, TypeError):
                                    continue

                # Check if it's a single dictionary result (when batch size is 1)
                if not resultsById and "id" in parsedResults:
                    try:
                        resultsById[int(parsedResults["id"])] = parsedResults
                    except (ValueError, TypeError):
                        pass

    except Exception as e:
        print(f"Error in LLM batch call: {e}")

    return resultsById


def setupWebDriver():
    driver = webdriver.Chrome()
    return driver


def runDriver():
    dbController.initDb()  # Ensure cache DB table is created
    driver = setupWebDriver()
    
    # ALDI
    aldiCategories = ALDI_CATEGORIES

    for aldiCategory in aldiCategories:
        print(f" -- Category : {aldiCategory} -- ")
        aldi.aldiScraper(
            driver,
            groceryCategory=aldiCategory,
            dbController=dbController,
        )
        print(" -- -- -- -- -- -- -- -- ")

    driver.quit()


if __name__ == "__main__":
    runDriver()
