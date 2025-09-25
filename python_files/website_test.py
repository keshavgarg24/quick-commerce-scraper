import requests
from bs4 import BeautifulSoup
import time
import json
import logging
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from urllib.parse import urljoin
import re

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

BASE_URL = "https://www.lotswholesale.com"

def setup_selenium():
    """Set up Selenium WebDriver"""
    try:
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920x1080")
        chrome_options.add_argument("--user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36")
        
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        logger.info("Selenium WebDriver setup successful")
        return driver
    except Exception as e:
        logger.error(f"Failed to setup Selenium: {str(e)}")
        return None

def test_website_access():
    """Test if we can access the website and get content"""
    driver = setup_selenium()
    if not driver:
        logger.error("Cannot proceed without Selenium")
        return
    
    try:
        # Test category page
        test_url = "https://www.lotswholesale.com/category/chocolates-candies"
        logger.info(f"Testing access to: {test_url}")
        
        driver.get(test_url)
        time.sleep(5)  # Wait for page to load
        
        # Get page title
        title = driver.title
        logger.info(f"Page title: {title}")
        
        # Get page source
        page_source = driver.page_source
        soup = BeautifulSoup(page_source, 'html.parser')
        
        # Print some basic info
        logger.info(f"Page source length: {len(page_source)} characters")
        
        # Look for any links that might be products
        all_links = soup.find_all('a', href=True)
        logger.info(f"Found {len(all_links)} links on page")
        
        product_like_links = []
        for link in all_links:
            href = link.get('href', '')
            if any(keyword in href.lower() for keyword in ['/product', 'product/', '/p/']):
                product_like_links.append(href)
        
        logger.info(f"Found {len(product_like_links)} product-like links")
        
        # Show first few product links
        for i, link in enumerate(product_like_links[:5]):
            logger.info(f"Product link {i+1}: {link}")
        
        # Look for specific elements that might indicate products
        product_selectors = [
            '[class*="product"]',
            '[class*="card"]',
            '[href*="/product"]',
            'img[src*="PRODUCT_"]'
        ]
        
        for selector in product_selectors:
            elements = soup.select(selector)
            if elements:
                logger.info(f"Found {len(elements)} elements with selector: {selector}")
                # Show first element
                if elements:
                    logger.info(f"First element: {str(elements[0])[:200]}...")
        
        # Try to find any text that might be product names
        text_content = soup.get_text()
        logger.info(f"Page text content length: {len(text_content)} characters")
        
        # Look for common product-related words
        product_keywords = ['chocolate', 'candy', 'biscuit', 'price', '₹']
        for keyword in product_keywords:
            count = text_content.lower().count(keyword.lower())
            if count > 0:
                logger.info(f"Found '{keyword}' {count} times in page content")
        
        # Save page source for manual inspection
        with open('page_source_test.html', 'w', encoding='utf-8') as f:
            f.write(page_source)
        logger.info("Page source saved to 'page_source_test.html' for manual inspection")
        
        # Try a specific product page if we found any links
        if product_like_links:
            test_product_url = urljoin(BASE_URL, product_like_links[0])
            logger.info(f"Testing product page: {test_product_url}")
            
            driver.get(test_product_url)
            time.sleep(5)
            
            product_page_source = driver.page_source
            product_soup = BeautifulSoup(product_page_source, 'html.parser')
            
            # Look for title
            title_selectors = ['h1', 'title', '[class*="title"]', '[class*="Title"]']
            for selector in title_selectors:
                element = product_soup.select_one(selector)
                if element:
                    logger.info(f"Product title with '{selector}': {element.get_text(strip=True)}")
            
            # Look for images
            images = product_soup.find_all('img')
            product_images = [img.get('src') for img in images if img.get('src') and 'PRODUCT_' in img.get('src', '')]
            logger.info(f"Found {len(product_images)} product images")
            
            # Save product page source
            with open('product_page_source_test.html', 'w', encoding='utf-8') as f:
                f.write(product_page_source)
            logger.info("Product page source saved to 'product_page_source_test.html'")
    
    except Exception as e:
        logger.error(f"Error during website testing: {str(e)}")
    
    finally:
        driver.quit()

if __name__ == "__main__":
    test_website_access()
