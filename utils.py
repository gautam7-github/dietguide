from selenium import webdriver

def limitWords(text, maxWords):
    if not text:
        return ""
    words = text.split()
    if len(words) > maxWords:
        return " ".join(words[:maxWords])
    return text

def setupWebDriver():
    try:
        driver = webdriver.Chrome()
        return driver
    except Exception as e:
        print(f"ERR -- Error setting up web driver: {e}")
        raise e
