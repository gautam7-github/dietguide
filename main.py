import db as dbController
from config import ALDI_CATEGORIES
from utils import setupWebDriver
from scrapers import aldi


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
