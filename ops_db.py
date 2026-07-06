import sqlite3
from config import (
    DATABASE_PATH,
    PRODUCTS_TABLE,
    CLASSIFICATIONS_TABLE,
    CONSTANTS,
    DIET_CRITERIA,
    DISALLOWED_KEYWORDS,
    NON_DAIRY_KEYWORDS,
)


def initDb(dbPath=DATABASE_PATH):
    conn = sqlite3.connect(dbPath)
    cursor = conn.cursor()

    # 1. Create products table
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {PRODUCTS_TABLE} (
            brand TEXT,
            name TEXT,
            category TEXT,
            price TEXT,
            quantity TEXT,
            perUnitPrice TEXT,
            capturedAt TEXT,
            source TEXT,
            PRIMARY KEY (brand, name, category)
        );
    """)

    # 2. Create classifications table
    cursor.execute(f"""
        CREATE TABLE IF NOT EXISTS {CLASSIFICATIONS_TABLE} (
            brand TEXT,
            name TEXT,
            category TEXT,
            isGoodForDiet INTEGER,
            reason TEXT,
            suggestedUse TEXT,
            capturedAt TEXT,
            PRIMARY KEY (brand, name, category)
        );
    """)

    conn.commit()
    conn.close()


def saveProduct(productInfo, dbPath=DATABASE_PATH):
    conn = sqlite3.connect(dbPath)
    cursor = conn.cursor()
    cursor.execute(
        f"""
        INSERT OR REPLACE INTO {PRODUCTS_TABLE} (
            brand, name, category, price, quantity, perUnitPrice, capturedAt, source
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """,
        (
            productInfo["brand"],
            productInfo["name"],
            productInfo["category"],
            productInfo["price"],
            productInfo["quantity"],
            productInfo["perUnitPrice"],
            productInfo["capturedAt"],
            productInfo.get("source", "UNKNOWN"),
        ),
    )
    conn.commit()
    conn.close()


def getCachedClassification(brand, name, category, dbPath=DATABASE_PATH):
    conn = sqlite3.connect(dbPath)
    cursor = conn.cursor()
    cursor.execute(
        f"""
        SELECT isGoodForDiet, reason, suggestedUse, capturedAt
        FROM {CLASSIFICATIONS_TABLE}
        WHERE brand = ? AND name = ? AND category = ?
    """,
        (brand, name, category),
    )
    row = cursor.fetchone()
    conn.close()
    if row:
        return {
            "brand": brand,
            "name": name,
            "category": category,
            "isGoodForDiet": bool(row[0]) if row[0] is not None else None,
            "reason": row[1],
            "suggestedUse": row[2],
            "capturedAt": row[3],
        }
    return None


def saveToCache(productInfo, dbPath=DATABASE_PATH):
    conn = sqlite3.connect(dbPath)
    cursor = conn.cursor()
    isGood = (
        int(productInfo["isGoodForDiet"])
        if productInfo["isGoodForDiet"] is not None
        else None
    )
    cursor.execute(
        f"""
        INSERT OR REPLACE INTO {CLASSIFICATIONS_TABLE} (
            brand, name, category, isGoodForDiet, reason, suggestedUse, capturedAt
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """,
        (
            productInfo["brand"],
            productInfo["name"],
            productInfo["category"],
            isGood,
            productInfo["reason"],
            productInfo["suggestedUse"],
            productInfo["capturedAt"],
        ),
    )
    conn.commit()
    conn.close()
