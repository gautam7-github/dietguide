import json
import ollama
from config import CONSTANTS, DIET_CRITERIA, DISALLOWED_KEYWORDS, NON_DAIRY_KEYWORDS, ALLOWED_KEYWORDS

def localClassifyProduct(productInfo):
    nameLower = productInfo["name"].lower()
    brandLower = productInfo["brand"].lower()
    
    # 1. Check exclusions (red meat, pork, seafood, sweets, junk food, alcohol, etc.)
    for kw in DISALLOWED_KEYWORDS:
        if kw in nameLower or kw in brandLower:
            # Skip if it is clearly a meat substitute / veggie option
            if any(veg in nameLower for veg in ["vegan", "vegetarian", "meat-free", "plant-based"]):
                continue
            return {
                "isGoodForDiet": False,
                "reason": f"Disallowed category (red meat, pork, seafood, sweets, or alcohol: '{kw}')",
                "suggestedUse": "Avoid"
            }
            
    # 2. Check inclusions (chicken, eggs, dairy, protein, oats, beans, veggies, fruits, nuts)
    for kw in ALLOWED_KEYWORDS:
        if kw in nameLower or kw in brandLower:
            # For mandatory dairy milk, we can return the resolved dict immediately
            if kw == "milk" and not any(nd in nameLower for nd in NON_DAIRY_KEYWORDS):
                return {
                    "isGoodForDiet": True,
                    "reason": "Mandatory Dairy Product (Hindu Diet)",
                    "suggestedUse": "Consume daily as mandatory item"
                }
            
            # For other allowed items, mark as True but leave reason/suggestedUse for the LLM to populate
            return {
                "isGoodForDiet": True,
                "reason": None,
                "suggestedUse": None
            }
            
    # 3. Fallback: If it matches nothing in allowed, default to False
    return {
        "isGoodForDiet": False,
        "reason": "Not a primary target food for lean/high-protein student diet",
        "suggestedUse": "Avoid"
    }

from pydantic import BaseModel, Field
from pydantic_ai import Agent
from pydantic_ai.models.ollama import OllamaModel

class ProductReason(BaseModel):
    id: int = Field(description="The integer index of the product from the batch list.")
    reason: str = Field(description="A professional explanation of why this product fits the diet plan (max 20 words).")
    suggestedUse: str = Field(description="A recommended intake or usage suggestion (max 10 words).")

class BatchResponse(BaseModel):
    results: list[ProductReason] = Field(description="List of product reasons.")

# Initialize the OllamaModel and PydanticAI Agent
llmModel = OllamaModel(model_name=CONSTANTS["LLM"]["MODEL"])
agent = Agent(llmModel, result_type=BatchResponse, retries=3)

def runOllamaModelForResponseBatch(productsBatch):
    promptItems = []
    for idx, p in enumerate(productsBatch):
        promptItems.append({
            "id": idx,
            "brand": p["brand"],
            "name": p["name"],
            "price": p["price"],
            "category": p["category"]
        })
        
    fullPrompt = f"""
    You are given a list of products that have already been selected as good/acceptable for a lean, high-protein diet plan.
    For each product, generate a professional explanation of why it fits this diet, and a recommended intake/usage suggestion.
    
    Diet plan criteria:
    {DIET_CRITERIA}
    
    Products list:
    {json.dumps(promptItems, indent=2)}
    
    CRITICAL RULES:
    1. Do NOT use double quotes (") or single quotes (') inside the text values for "reason" or "suggestedUse". E.g., write "High protein source" instead of "High protein 'source'" or "High protein \"source\"".
    2. Do NOT include newlines, carriage returns, or control characters inside the text values.
    """

    resultsById = {}
    try:
        result = agent.run_sync(fullPrompt)
        for item in result.data.results:
            resultsById[item.id] = {
                "id": item.id,
                "reason": item.reason,
                "suggestedUse": item.suggestedUse
            }
                        
    except Exception as e:
        print(f"ERR -- Error in LLM batch call: {e}")
        
    return resultsById
