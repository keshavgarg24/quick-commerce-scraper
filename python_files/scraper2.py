import requests
from bs4 import BeautifulSoup
import csv
import os
import time
import json
from rapidfuzz import process, fuzz
from urllib.parse import urljoin, urlparse
import re
from datetime import datetime
import logging
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading
from queue import Queue
import pandas as pd

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

BASE_URL = "https://www.lotswholesale.com"

class IncrementalScraper:
    def __init__(self, max_workers=3):
        self.max_workers = max_workers
        self.scraped_products = []
        self.failed_urls = []
        self.processed_count = 0
        self.total_expected = 0
        self.lock = threading.Lock()
        self.drivers = Queue()
        self.already_scraped_urls = set()
        self.existing_products = []
        self.setup_drivers()

    def setup_drivers(self):
        """Set up multiple WebDriver instances for parallel processing"""
        logger.info(f"Setting up {self.max_workers} WebDriver instances...")
        
        chrome_options = Options()
        chrome_options.add_argument("--headless")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-gpu")
        chrome_options.add_argument("--window-size=1920x1080")
        chrome_options.add_argument("--disable-images")  # Faster loading
        chrome_options.add_argument("--disable-javascript")  # We don't need JS for product details
        
        service = Service(ChromeDriverManager().install())
        
        for i in range(self.max_workers):
            try:
                driver = webdriver.Chrome(service=service, options=chrome_options)
                self.drivers.put(driver)
                logger.info(f"WebDriver {i+1} setup successful")
            except Exception as e:
                logger.error(f"Failed to setup WebDriver {i+1}: {str(e)}")

    def load_existing_scraped_data(self):
        """Load all previously scraped product URLs and data"""
        logger.info("Loading existing scraped data...")
        
        # Load from batch CSV files
        batch_files = [f for f in os.listdir('.') if f.startswith('batch_products_') and f.endswith('.csv')]
        
        for file in sorted(batch_files):
            try:
                df = pd.read_csv(file)
                if 'Product URL' in df.columns:
                    urls = df['Product URL'].dropna().tolist()
                    self.already_scraped_urls.update(urls)
                    
                    # Also load the actual product data
                    for _, row in df.iterrows():
                        product_dict = row.to_dict()
                        self.existing_products.append(product_dict)
                    
                    logger.info(f"Loaded {len(urls)} URLs from {file}")
            except Exception as e:
                logger.warning(f"Error loading {file}: {str(e)}")
        
        # Load from batch progress JSON files
        progress_files = [f for f in os.listdir('.') if f.startswith('batch_progress_') and f.endswith('.json')]
        
        for file in sorted(progress_files):
            try:
                with open(file, 'r') as f:
                    data = json.load(f)
                    for product in data.get('scraped_products', []):
                        if 'Product URL' in product:
                            url = product['Product URL']
                            if url not in self.already_scraped_urls:
                                self.already_scraped_urls.add(url)
                                self.existing_products.append(product)
            except Exception as e:
                logger.warning(f"Error loading {file}: {str(e)}")
        
        logger.info(f"Total already scraped URLs loaded: {len(self.already_scraped_urls)}")
        logger.info(f"Total existing products loaded: {len(self.existing_products)}")

    def load_discovered_product_links(self):
        """Load the previously discovered product links"""
        if not os.path.exists('discovered_product_links.json'):
            logger.error("discovered_product_links.json not found. Run production_scraper.py first to discover all product links.")
            return []
        
        try:
            with open('discovered_product_links.json', 'r') as f:
                all_links = json.load(f)
            logger.info(f"Loaded {len(all_links)} total product links from discovery file")
            return all_links
        except Exception as e:
            logger.error(f"Error loading discovered product links: {str(e)}")
            return []

    def get_remaining_product_links(self):
        """Get only the product links that haven't been scraped yet"""
        logger.info("Determining remaining products to scrape...")
        
        # Load all discovered links
        all_links = self.load_discovered_product_links()
        
        if not all_links:
            return []
        
        # Load existing scraped data
        self.load_existing_scraped_data()
        
        # Filter out already scraped ones
        remaining_links = [link for link in all_links if link not in self.already_scraped_urls]
        
        logger.info(f"Total product links discovered: {len(all_links)}")
        logger.info(f"Already scraped products: {len(self.already_scraped_urls)}")
        logger.info(f"Remaining products to scrape: {len(remaining_links)}")
        
        return remaining_links

    def get_driver(self):
        """Get a driver from the pool"""
        return self.drivers.get()

    def return_driver(self, driver):
        """Return a driver to the pool"""
        self.drivers.put(driver)

    def get_page_source(self, url, driver, wait_time=3):
        """Get page source using provided driver"""
        try:
            driver.get(url)
            time.sleep(wait_time)
            return driver.page_source
        except Exception as e:
            logger.error(f"Error getting page source for {url}: {str(e)}")
            return None

    def extract_product_data(self, product_url):
        """Extract comprehensive product data from a single product page"""
        driver = self.get_driver()
        
        try:
            page_source = self.get_page_source(product_url, driver, wait_time=5)
            if not page_source:
                return None
            
            soup = BeautifulSoup(page_source, 'html.parser')
            
            # Initialize product data
            product_data = {
                'Product ID': product_url.split('/')[-1],
                'Title': '',
                'Slug': '',
                'Category': '',
                'Sub-Category': '',
                'Short Description': '',
                'Detailed Description': '',
                'Tags': '',
                'Brand': '',
                'Stock Available': 'Unknown',
                'Minimum Order Quantity': '1',
                'Maximum Order Quantity': '',
                'Sale Price': '',
                'Regular Price': '',
                'Shelf Life': '',
                'Nutritional Info': '',
                'Country of Origin': '',
                'Vegan': 'Unknown',
                'Cash on Delivery': 'Available',
                'Images': '',
                'Product URL': product_url,
                'Weight': '',
                'Material': '',
                'Manufacturer': '',
                'Supplier': '',
                'Item Number': '',
                'Pack Type': '',
                'Nature of Product': '',
                'Discount Percentage': ''
            }
            
            # Extract title using multiple methods
            title_selectors = [
                'h1',
                'title',
                '[class*="title"]',
                '[class*="Title"]',
                'meta[property="og:title"]'
            ]
            
            for selector in title_selectors:
                if selector.startswith('meta'):
                    element = soup.select_one(selector)
                    title = element.get('content', '') if element else ''
                else:
                    element = soup.select_one(selector)
                    title = element.get_text(strip=True) if element else ''
                
                if title:
                    # Clean title
                    if 'Lots Wholesale' in title:
                        title = title.split('|')[0].strip()
                    title = re.sub(r'\s*(In Stock|Out of Stock).*$', '', title, flags=re.IGNORECASE)
                    
                    if title and len(title) > 3:
                        product_data['Title'] = title
                        product_data['Short Description'] = title
                        product_data['Slug'] = re.sub(r'[^a-zA-Z0-9\s-]', '', title.lower()).replace(' ', '-')
                        break
            
            # Extract ALL images - this is critical
            images = []
            
            # Multiple strategies to find product images
            image_strategies = [
                # Strategy 1: Direct product image selectors
                {'selector': 'img[src*="PRODUCT_"]', 'attr': 'src'},
                {'selector': 'img[data-src*="PRODUCT_"]', 'attr': 'data-src'},
                
                # Strategy 2: Images in product galleries
                {'selector': '.product-detail-image-resize img', 'attr': 'src'},
                {'selector': '.pd-slider-nav img', 'attr': 'src'},
                {'selector': '.slick-track img', 'attr': 'src'},
                
                # Strategy 3: Images with specific classes
                {'selector': 'img.iiz__img', 'attr': 'src'},
                {'selector': 'img.productImage', 'attr': 'src'},
                {'selector': 'img.w-100', 'attr': 'src'},
                
                # Strategy 4: Images in containers
                {'selector': '.ProductImage__Container img', 'attr': 'src'},
                {'selector': '[class*="product"] img', 'attr': 'src'},
                
                # Strategy 5: All images with tbn-prod-assets (their CDN)
                {'selector': 'img[src*="tbn-prod-assets"]', 'attr': 'src'},
                {'selector': 'img[data-src*="tbn-prod-assets"]', 'attr': 'data-src'},
            ]
            
            for strategy in image_strategies:
                for img in soup.select(strategy['selector']):
                    src = img.get(strategy['attr'])
                    if src:
                        if not src.startswith('http'):
                            src = urljoin(BASE_URL, src)
                        
                        # Only add if it's a product image
                        if any(keyword in src for keyword in ['PRODUCT_', 'tbn-prod-assets']) and src not in images:
                            images.append(src)
            
            # Remove duplicates while preserving order
            unique_images = []
            for img in images:
                if img not in unique_images:
                    unique_images.append(img)
            
            product_data['Images'] = '|'.join(unique_images)
            
            # Extract prices with multiple strategies
            # Sale Price
            price_selectors = [
                '.price',
                '[class*="price"]',
                '.product-detail__TextPrice-sc-1k47nh4-0 .price',
                '.mb-0.price',
                '[class*="Price"]'
            ]
            
            for selector in price_selectors:
                element = soup.select_one(selector)
                if element:
                    price_text = element.get_text(strip=True)
                    price_match = re.search(r'₹\s*([\d,]+(?:\.\d{2})?)', price_text)
                    if price_match:
                        product_data['Sale Price'] = price_match.group(1).replace(',', '')
                        break
            
            # Regular Price (MRP)
            mrp_selectors = [
                '.mrp',
                '[class*="mrp"]',
                '.pd-mrp .mrp',
                '[class*="MRP"]'
            ]
            
            for selector in mrp_selectors:
                element = soup.select_one(selector)
                if element:
                    mrp_text = element.get_text(strip=True)
                    mrp_match = re.search(r'₹\s*([\d,]+(?:\.\d{2})?)', mrp_text)
                    if mrp_match:
                        product_data['Regular Price'] = mrp_match.group(1).replace(',', '')
                        break
            
            # Extract discount percentage
            discount_patterns = [
                r'(\d+)%\s*OFF',
                r'(\d+)%\s*off',
                r'Save\s*(\d+)%',
                r'Discount\s*(\d+)%'
            ]
            
            page_text = soup.get_text()
            for pattern in discount_patterns:
                match = re.search(pattern, page_text, re.IGNORECASE)
                if match:
                    product_data['Discount Percentage'] = match.group(1)
                    break
            
            # Extract product details table - comprehensive approach
            tables = soup.find_all('table')
            for table in tables:
                for row in table.find_all('tr'):
                    cells = row.find_all(['td', 'th'])
                    if len(cells) == 2:
                        key = cells[0].get_text(strip=True).replace(':', '').strip().lower()
                        value = cells[1].get_text(strip=True)
                        
                        # Map all possible field variations
                        field_mapping = {
                            'brand': 'Brand',
                            'country of origin': 'Country of Origin',
                            'weight': 'Weight',
                            'manufactured by': 'Manufacturer',
                            'manufacturer': 'Manufacturer',
                            'supplier': 'Supplier',
                            'item number': 'Item Number',
                            'pack type': 'Pack Type',
                            'nature of product': 'Nature of Product',
                            'case pack size': 'Minimum Order Quantity',
                            'ideal for': 'Detailed Description',
                            'description': 'Detailed Description',
                            'shelf life': 'Shelf Life',
                            'material': 'Material',
                            'net weight': 'Weight',
                            'gross weight': 'Weight'
                        }
                        
                        for field_key, field_name in field_mapping.items():
                            if field_key in key and value:
                                product_data[field_name] = value
                                break
            
            # Extract stock status
            stock_indicators = ['in stock', 'out of stock', 'available', 'unavailable']
            page_text_lower = page_text.lower()
            
            for indicator in stock_indicators:
                if indicator in page_text_lower:
                    if 'in stock' in indicator or 'available' in indicator:
                        product_data['Stock Available'] = 'Yes'
                    else:
                        product_data['Stock Available'] = 'No'
                    break
            
            # Extract category information from breadcrumbs or URL
            category_selectors = [
                'nav a[href*="/category/"]',
                '.breadcrumb a[href*="/category/"]',
                'a[href*="/category/"]'
            ]
            
            categories = []
            for selector in category_selectors:
                for link in soup.select(selector):
                    text = link.get_text(strip=True)
                    if text and text.lower() not in ['home', 'categories', 'all categories']:
                        categories.append(text)
            
            if categories:
                product_data['Category'] = categories[0]
                if len(categories) > 1:
                    product_data['Sub-Category'] = categories[1]
            
            # Determine vegan status based on comprehensive analysis
            content_to_analyze = f"{product_data['Title']} {product_data['Category']} {product_data['Detailed Description']}".lower()
            
            non_vegan_keywords = [
                'milk', 'dairy', 'cheese', 'butter', 'cream', 'egg', 'meat', 'fish', 
                'chicken', 'mutton', 'beef', 'pork', 'honey', 'gelatin', 'whey'
            ]
            
            vegan_keywords = [
                'veg', 'vegetarian', 'plant', 'fruit', 'vegetable', 'vegan'
            ]
            
            if any(keyword in content_to_analyze for keyword in non_vegan_keywords):
                product_data['Vegan'] = 'No'
            elif any(keyword in content_to_analyze for keyword in vegan_keywords):
                product_data['Vegan'] = 'Yes'
            else:
                product_data['Vegan'] = 'Unknown'
            
            # Create comprehensive tags
            tags = []
            if product_data['Category']:
                tags.append(product_data['Category'])
            if product_data['Sub-Category']:
                tags.append(product_data['Sub-Category'])
            if product_data['Brand']:
                tags.append(product_data['Brand'])
            if product_data['Nature of Product']:
                tags.append(product_data['Nature of Product'])
            
            product_data['Tags'] = ', '.join(filter(None, tags))
            
            # Thread-safe logging
            with self.lock:
                self.processed_count += 1
                logger.info(f"Scraped {self.processed_count}/{self.total_expected}: {product_data['Title'][:50]}...")
            
            return product_data
        
        except Exception as e:
            logger.error(f"Error extracting data from {product_url}: {str(e)}")
            return None
        
        finally:
            self.return_driver(driver)

    def save_progress(self, filename=None):
        """Save current progress with timestamp"""
        if filename is None:
            filename = f"incremental_progress_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        progress_data = {
            'scraped_products': self.scraped_products,
            'failed_urls': self.failed_urls,
            'processed_count': self.processed_count,
            'total_expected': self.total_expected,
            'timestamp': datetime.now().isoformat(),
            'success_rate': f"{(len(self.scraped_products) / max(self.processed_count, 1)) * 100:.2f}%"
        }
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(progress_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Progress saved: {len(self.scraped_products)} successful, {len(self.failed_urls)} failed")

    def scrape_products_parallel(self, product_links, batch_size=50):
        """Scrape products in parallel with batching for memory management"""
        logger.info(f"Starting parallel scraping of {len(product_links)} remaining products...")
        
        total_batches = (len(product_links) + batch_size - 1) // batch_size
        
        for batch_num in range(total_batches):
            start_idx = batch_num * batch_size
            end_idx = min(start_idx + batch_size, len(product_links))
            batch_links = product_links[start_idx:end_idx]
            
            logger.info(f"Processing batch {batch_num + 1}/{total_batches} ({len(batch_links)} products)")
            
            with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
                future_to_url = {
                    executor.submit(self.extract_product_data, url): url 
                    for url in batch_links
                }
                
                for future in as_completed(future_to_url):
                    url = future_to_url[future]
                    try:
                        product_data = future.result(timeout=30)
                        if product_data:
                            with self.lock:
                                self.scraped_products.append(product_data)
                        else:
                            with self.lock:
                                self.failed_urls.append(url)
                    except Exception as e:
                        logger.error(f"Error processing {url}: {str(e)}")
                        with self.lock:
                            self.failed_urls.append(url)
            
            # Save progress after each batch
            if (batch_num + 1) % 5 == 0 or batch_num == total_batches - 1:
                self.save_progress(f"incremental_progress_batch_{batch_num + 1}.json")
                self.save_products_csv(f"incremental_products_batch_{batch_num + 1}.csv")
            
            # Brief pause between batches
            time.sleep(2)

    def save_products_csv(self, filename):
        """Save products to CSV with comprehensive fields"""
        if not self.scraped_products:
            logger.warning("No products to save")
            return
        
        # Comprehensive field order for the final CSV
        fieldnames = [
            'Product ID', 'Title', 'Slug', 'Category', 'Sub-Category',
            'Short Description', 'Detailed Description', 'Tags', 'Brand', 'Stock Available',
            'Minimum Order Quantity', 'Maximum Order Quantity', 'Sale Price', 'Regular Price',
            'Shelf Life', 'Nutritional Info', 'Country of Origin', 'Vegan',
            'Cash on Delivery', 'Images', 'Product URL', 'Weight', 'Material', 'Manufacturer',
            'Supplier', 'Item Number', 'Pack Type', 'Nature of Product', 'Discount Percentage'
        ]
        
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(self.scraped_products)
        
        logger.info(f"Saved {len(self.scraped_products)} products to {filename}")

    def combine_all_products(self):
        """Combine existing products with newly scraped products"""
        logger.info("Combining existing and newly scraped products...")
        
        all_products = []
        
        # Add existing products
        all_products.extend(self.existing_products)
        logger.info(f"Added {len(self.existing_products)} existing products")
        
        # Add newly scraped products
        all_products.extend(self.scraped_products)
        logger.info(f"Added {len(self.scraped_products)} newly scraped products")
        
        logger.info(f"Total combined products: {len(all_products)}")
        
        return all_products

    def load_existing_catalogue(self, file_path="catalogue.csv"):
        """Load and parse the existing catalogue"""
        logger.info(f"Loading existing catalogue from {file_path}")
        products = []
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                lines = content.split('\n')
                current_category = ''
                current_subcategory = ''
                
                for line_num, line in enumerate(lines, 1):
                    line = line.strip()
                    if not line:
                        continue
                    
                    parts = [part.strip() for part in line.split(',')]
                    
                    # Skip lines that don't have enough parts
                    if len(parts) < 3:
                        continue
                    
                    # Category line (has content in first column, empty in others)
                    if parts[0] and not parts[1] and not parts[2]:
                        if parts[0] not in ['Product Name', 'MRP (₹)', 'Rate (₹)']:
                            # Check if it's a main category or subcategory
                            if any(cat in parts[0].upper() for cat in ['CHOCOLATES', 'BISCUITS', 'SNACKS', 'TEA', 'HEALTH', 'FACE', 'HAIR', 'CLEANING', 'BABY']):
                                current_category = parts[0]
                                current_subcategory = ''
                            else:
                                current_subcategory = parts[0]
                        continue
                    
                    # Header line
                    if parts[0] == 'Product Name':
                        continue
                    
                    # Product line
                    if len(parts) >= 3 and parts[0] and parts[1] and parts[2]:
                        try:
                            products.append({
                                'Product Name': parts[0],
                                'MRP (₹)': parts[1],
                                'Rate (₹)': parts[2],
                                'Category': current_category,
                                'Sub-Category': current_subcategory
                            })
                        except Exception as e:
                            logger.warning(f"Error parsing line {line_num}: {line[:50]}... - {str(e)}")
                            continue
        
        except Exception as e:
            logger.error(f"Error loading catalogue: {str(e)}")
            return []
        
        logger.info(f"Loaded {len(products)} products from existing catalogue")
        return products

    def merge_catalogues(self, existing_catalogue, all_scraped_products):
        """Advanced catalogue merging with fuzzy matching"""
        logger.info(f"Merging {len(existing_catalogue)} existing catalogue with {len(all_scraped_products)} scraped products...")
        
        # Create lookup dictionaries
        scraped_dict = {}
        for product in all_scraped_products:
            title = product.get('Title', '')
            if title:
                scraped_dict[title] = product
        
        scraped_titles = list(scraped_dict.keys())
        merged_products = []
        match_stats = {'exact': 0, 'fuzzy': 0, 'no_match': 0}
        
        for existing_product in existing_catalogue:
            existing_name = existing_product['Product Name']
            matched = False
            
            # Try exact match first
            if existing_name in scraped_dict:
                matched_product = scraped_dict[existing_name]
                merged_product = {**existing_product, **matched_product, 'Match_Type': 'Exact', 'Match_Score': 100}
                merged_products.append(merged_product)
                match_stats['exact'] += 1
                matched = True
                del scraped_dict[existing_name]
                scraped_titles.remove(existing_name)
            else:
                # Try fuzzy matching
                if scraped_titles:
                    match_result = process.extractOne(
                        existing_name,
                        scraped_titles,
                        scorer=fuzz.token_sort_ratio,
                        score_cutoff=75
                    )
                    
                    if match_result:
                        matched_title = match_result[0]
                        matched_product = scraped_dict[matched_title]
                        
                        merged_product = {
                            **existing_product,
                            **matched_product,
                            'Match_Type': 'Fuzzy',
                            'Match_Score': match_result[1],
                            'Original_Product_Name': existing_name
                        }
                        merged_products.append(merged_product)
                        match_stats['fuzzy'] += 1
                        matched = True
                        
                        del scraped_dict[matched_title]
                        scraped_titles.remove(matched_title)
            
            if not matched:
                # No match found - keep original with placeholder scraped data
                merged_product = {
                    **existing_product,
                    'Images': '',
                    'Product ID': '',
                    'Stock Available': 'Unknown',
                    'Brand': '',
                    'Country of Origin': '',
                    'Match_Type': 'No Match',
                    'Match_Score': 0,
                    'Original_Product_Name': existing_name
                }
                merged_products.append(merged_product)
                match_stats['no_match'] += 1
        
        # Add remaining unmatched scraped products
        for remaining_product in scraped_dict.values():
            remaining_product['Match_Type'] = 'New Product'
            remaining_product['Match_Score'] = 100
            remaining_product['Original_Product_Name'] = 'New Product'
            merged_products.append(remaining_product)
        
        logger.info(f"Merge complete: {match_stats['exact']} exact matches, {match_stats['fuzzy']} fuzzy matches, {match_stats['no_match']} no matches, {len(scraped_dict)} new products")
        
        return merged_products

    def save_merged_csv(self, merged_products, filename):
        """Save merged catalogue to CSV"""
        if not merged_products:
            logger.warning("No merged products to save")
            return
        
        # Extended fieldnames for merged data
        fieldnames = [
            'Product ID', 'Title', 'Original_Product_Name', 'Slug', 'Category', 'Sub-Category',
            'Short Description', 'Detailed Description', 'Tags', 'Brand', 'Stock Available',
            'Minimum Order Quantity', 'Maximum Order Quantity', 'Sale Price', 'Regular Price',
            'MRP (₹)', 'Rate (₹)', 'Shelf Life', 'Nutritional Info', 'Country of Origin', 'Vegan',
            'Cash on Delivery', 'Images', 'Product URL', 'Weight', 'Material', 'Manufacturer',
            'Supplier', 'Item Number', 'Pack Type', 'Nature of Product', 'Discount Percentage',
            'Match_Type', 'Match_Score'
        ]
        
        with open(filename, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            writer.writerows(merged_products)
        
        logger.info(f"Saved {len(merged_products)} merged products to {filename}")

    def cleanup(self):
        """Clean up all WebDriver instances"""
        logger.info("Cleaning up WebDriver instances...")
        while not self.drivers.empty():
            driver = self.drivers.get()
            try:
                driver.quit()
            except:
                pass

    def run_incremental_scrape(self):
        """Run the incremental scraping process - only scrape remaining products"""
        start_time = datetime.now()
        logger.info("="*80)
        logger.info("STARTING INCREMENTAL SCRAPING (REMAINING PRODUCTS ONLY)")
        logger.info("="*80)
        
        try:
            # Step 1: Get remaining product links
            remaining_links = self.get_remaining_product_links()
            
            if not remaining_links:
                logger.info("No remaining products to scrape! All products have been scraped.")
                
                # Still combine and create final files
                all_products = self.combine_all_products()
                self.save_products_csv("complete_all_scraped_products.csv")
                
                # Load existing catalogue and merge
                existing_catalogue = self.load_existing_catalogue("catalogue.csv")
                if existing_catalogue:
                    merged_products = self.merge_catalogues(existing_catalogue, all_products)
                    self.save_merged_csv(merged_products, "final_complete_merged_catalogue.csv")
                
                return
            
            # Step 2: Set total expected and scrape remaining products
            self.total_expected = len(remaining_links)
            self.scrape_products_parallel(remaining_links)
            
            # Step 3: Combine all products (existing + newly scraped)
            all_products = self.combine_all_products()
            
            # Step 4: Save complete scraped products
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            self.save_products_csv(f"complete_all_scraped_products_{timestamp}.csv")
            
            # Step 5: Load existing catalogue and merge
            existing_catalogue = self.load_existing_catalogue("catalogue.csv")
            
            if existing_catalogue:
                merged_products = self.merge_catalogues(existing_catalogue, all_products)
                self.save_merged_csv(merged_products, f"final_complete_merged_catalogue_{timestamp}.csv")
            
            # Step 6: Generate comprehensive summary
            end_time = datetime.now()
            duration = end_time - start_time
            
            summary = {
                'start_time': start_time.isoformat(),
                'end_time': end_time.isoformat(),
                'duration_minutes': duration.total_seconds() / 60,
                'total_products_in_system': len(all_products),
                'products_already_scraped': len(self.existing_products),
                'products_newly_scraped': len(self.scraped_products),
                'remaining_products_processed': len(remaining_links),
                'failed_products': len(self.failed_urls),
                'success_rate': f"{(len(self.scraped_products) / max(len(remaining_links), 1)) * 100:.2f}%",
                'products_with_images': len([p for p in all_products if p.get('Images')]),
                'products_with_prices': len([p for p in all_products if p.get('Sale Price')]),
                'categories_covered': len(set(p.get('Category', '') for p in all_products if p.get('Category'))),
                'brands_found': len(set(p.get('Brand', '') for p in all_products if p.get('Brand'))),
                'files_created': [
                    f"complete_all_scraped_products_{timestamp}.csv",
                    f"final_complete_merged_catalogue_{timestamp}.csv"
                ]
            }
            
            with open(f'incremental_scraping_summary_{timestamp}.json', 'w', encoding='utf-8') as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)
            
            # Final save
            self.save_progress(f"final_incremental_progress_{timestamp}.json")
            
            # Log completion
            logger.info("="*80)
            logger.info("INCREMENTAL SCRAPING COMPLETED SUCCESSFULLY!")
            logger.info(f"Duration: {duration}")
            logger.info(f"Total products in system: {len(all_products)}")
            logger.info(f"Previously scraped: {len(self.existing_products)}")
            logger.info(f"Newly scraped: {len(self.scraped_products)}")
            logger.info(f"Success rate: {summary['success_rate']}")
            logger.info(f"Products with images: {summary['products_with_images']}")
            logger.info(f"Files created:")
            for file in summary['files_created']:
                logger.info(f"  - {file}")
            logger.info("="*80)
            
        except Exception as e:
            logger.error(f"Critical error in incremental scraping process: {str(e)}")
            self.save_progress("error_incremental_progress.json")
            
        finally:
            self.cleanup()

def main():
    """Main execution function"""
    # Create incremental scraper with 3 parallel workers for efficiency
    scraper = IncrementalScraper(max_workers=3)
    scraper.run_incremental_scrape()

if __name__ == "__main__":
    main()
