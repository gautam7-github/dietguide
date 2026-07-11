import datetime
import math
from config import CONSTANTS
from selenium.webdriver.common.by import By
from classifier import localClassifyProduct, runOllamaModelForResponseBatch
from utils import limitWords


def aldiScraper(driver, groceryCategory=None, dbController=None):
    # Sanity Checks
    if not dbController:
        print("ERR -- No DB Controller in Aldi Scraper")
        return None

    if not groceryCategory:
        print("ERR -- No Grocery Category in Aldi Scraper")
        return None

    ALDI = CONSTANTS["ALDI"]

    initPageNumber = 1

    print(f"Starting Scraping for {groceryCategory}")

    constructedInitURL = (
        ALDI[f"{groceryCategory}_URL"] + ALDI["pageQuery"] + str(initPageNumber)
    )
    print(f"Navigating to Initial URL: {constructedInitURL}")

    driver.get(constructedInitURL)
    driver.implicitly_wait(15)

    # find total pages
    navElement = driver.find_element(By.CLASS_NAME, ALDI["pageCountClass"])
    try:
        finalNavElement = navElement.find_element(
            By.XPATH, "//a[@data-test='last-page']"
        )
    except Exception as e:
        print(f"ERR -- Error finding last page element: {e}")
        finalNavElement = navElement.find_elements(By.TAG_NAME, "a")[
            -2
        ]  # Fallback to second last link if 'last-page' not found
    totalPages = int(finalNavElement.get_attribute("innerText"))

    productsDiscovered = 0

    productsList = []
    # iterate over all the pages
    for pageNum in range(initPageNumber, totalPages + 1):
        # navigate
        constructedPageURL = (
            ALDI[f"{groceryCategory}_URL"] + ALDI["pageQuery"] + str(pageNum)
        )
        driver.get(constructedPageURL)
        print(f"Currently On Page {pageNum} | Total Pages: {totalPages}")

        # find products section
        mainSectionClassName = ALDI["mainSectionClassName"]
        driver.find_element(By.CLASS_NAME, mainSectionClassName)

        # find list of products
        productItemClassName = ALDI["productItemClassName"]
        productTitleClassName = ALDI["productTitleClassName"]
        allProductsOnPage = driver.find_elements(By.CLASS_NAME, productItemClassName)
        intAllProductsOnPage = len(allProductsOnPage)

        for productOnPage in allProductsOnPage:
            try:
                productItemInfo = productOnPage.find_element(
                    By.CLASS_NAME, productTitleClassName
                )
                productTitle = productItemInfo.get_attribute("title")
                productPrice = productItemInfo.find_element(
                    By.CLASS_NAME, "base-price__regular"
                ).get_attribute("innerText")
                productBrand = productItemInfo.find_element(
                    By.CLASS_NAME, "product-tile__brandname"
                ).get_attribute("innerText")
                productQuantity = productItemInfo.find_element(
                    By.CLASS_NAME, "product-tile__unit-of-measurement"
                ).get_attribute("innerText")
                productPerUnitPrice = productItemInfo.find_element(
                    By.CLASS_NAME, "product-tile__comparison-price"
                ).get_attribute("innerText")

                # capture in dict
                productCapturedInfo = {
                    "category": groceryCategory,
                    "brand": productBrand,
                    "name": productTitle,
                    "price": productPrice,
                    "quantity": productQuantity,
                    "perUnitPrice": productPerUnitPrice,
                    "isGoodForDiet": None,
                    "reason": None,
                    "suggestedUse": None,
                    "capturedAt": datetime.datetime.now().isoformat(),
                    "source": "Aldi",
                }

                # Save product details to the database products table
                dbController.saveProduct(productCapturedInfo)

                # 1. Check database cache
                cached = dbController.getCachedClassification(
                    productBrand, productTitle, groceryCategory
                )
                if cached:
                    productCapturedInfo["isGoodForDiet"] = cached["isGoodForDiet"]
                    productCapturedInfo["reason"] = cached["reason"]
                    productCapturedInfo["suggestedUse"] = cached["suggestedUse"]
                    productsList.append(productCapturedInfo)
                    continue

                # 2. Local rules classification
                localRes = localClassifyProduct(productCapturedInfo)
                productCapturedInfo["isGoodForDiet"] = localRes["isGoodForDiet"]
                productCapturedInfo["reason"] = localRes["reason"]
                productCapturedInfo["suggestedUse"] = localRes["suggestedUse"]

                if localRes["isGoodForDiet"] is False or localRes["reason"] is not None:
                    # Fully resolved (either rejected locally, or resolved mandatory dairy milk)
                    dbController.saveToCache(productCapturedInfo)
                    productsList.append(productCapturedInfo)
                else:
                    # Good for diet but needs LLM reasons
                    productsList.append(productCapturedInfo)
            except Exception as e:
                print(f"ERR -- Error processing product: {e}")
                continue

        productsDiscovered += intAllProductsOnPage
        print(
            f"Products Discovered on Current Page: {intAllProductsOnPage} | Total Discovered So Far: {productsDiscovered}"
        )

    # 4. Batch process all products that need LLM reasons
    unclassifiedProducts = [
        p for p in productsList if p["isGoodForDiet"] is True and p["reason"] is None
    ]
    if unclassifiedProducts:
        print(
            f"Scraped {len(productsList)} products. {len(unclassifiedProducts)} accepted items need LLM reasons."
        )
        batchSize = 15
        totalBatches = math.ceil(len(unclassifiedProducts) / batchSize)
        successfullyClassifiedCount = 0

        # Pass 1: Initial batch reasons generation
        for i in range(0, len(unclassifiedProducts), batchSize):
            batch = unclassifiedProducts[i : i + batchSize]
            currentBatchNum = i // batchSize + 1
            print(
                f"Generating reasons for batch {currentBatchNum} of {totalBatches} with Ollama model {CONSTANTS['LLM']['MODEL']}"
            )

            resultsById = runOllamaModelForResponseBatch(batch)
            batchSuccessCount = 0

            for idx, product in enumerate(batch):
                res = resultsById.get(idx)
                if res:
                    product["reason"] = limitWords(
                        res.get("reason", "Classified by LLM"), 20
                    )
                    product["suggestedUse"] = limitWords(
                        res.get("suggestedUse", ""), 10
                    )
                    batchSuccessCount += 1
                    dbController.saveToCache(product)

            successfullyClassifiedCount += batchSuccessCount
            print(
                f"Batch {currentBatchNum} completed: {batchSuccessCount} of {len(batch)} reasons successfully generated."
            )

        # Pass 2: Retry failed/unknown items in smaller batches
        failedProducts = [p for p in unclassifiedProducts if p["reason"] is None]
        if failedProducts:
            print(
                f"\nRetrying {len(failedProducts)} failed/unknown reasons at the end..."
            )
            retryBatchSize = 5
            totalRetryBatches = math.ceil(len(failedProducts) / retryBatchSize)

            for i in range(0, len(failedProducts), retryBatchSize):
                batch = failedProducts[i : i + retryBatchSize]
                currentBatchNum = i // retryBatchSize + 1
                print(
                    f"Retrying failed batch {currentBatchNum} of {totalRetryBatches} with Ollama..."
                )

                resultsById = runOllamaModelForResponseBatch(batch)

                for idx, product in enumerate(batch):
                    res = resultsById.get(idx)
                    if res:
                        product["reason"] = limitWords(
                            res.get("reason", "Classified by LLM"), 20
                        )
                        product["suggestedUse"] = limitWords(
                            res.get("suggestedUse", ""), 10
                        )
                        successfullyClassifiedCount += 1
                        dbController.saveToCache(product)

            # Apply default fallback for any items that still failed after retry
            stillFailedProducts = [p for p in failedProducts if p["reason"] is None]
            if stillFailedProducts:
                print(
                    f"{len(stillFailedProducts)} products still failed reason generation after retry."
                )
                for product in stillFailedProducts:
                    product["reason"] = "Healthy food option suitable for diet"
                    product["suggestedUse"] = "Use as needed"
                    # Note: We purposefully do NOT call saveToCache(product) here so future runs can retry them

        print(
            f"Total Ollama reason generation summary: {successfullyClassifiedCount} of {len(unclassifiedProducts)} reasons successfully generated."
        )
    else:
        print(
            f"Scraped {len(productsList)} products. All items resolved via cache or local rules."
        )

    print(
        f"Completed Scraping for {groceryCategory} | Total Products Discovered: {productsDiscovered}"
    )
