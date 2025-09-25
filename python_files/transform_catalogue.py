import json
import re
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def transform_catalogue_to_gc_format():
    """Transform catalogue.json to match gc_product.json format"""
    
    logger.info("Loading catalogue.json...")
    
    # Load the current catalogue.json
    try:
        with open('catalogue.json', 'r', encoding='utf-8') as f:
            catalogue_data = json.load(f)
        logger.info(f"✅ Loaded catalogue.json with {catalogue_data['catalogue_info']['total_products']} products")
    except FileNotFoundError:
        logger.error("❌ catalogue.json not found!")
        return
    
    # Extract all products from the nested structure
    all_products = []
    
    for category in catalogue_data.get('categories', []):
        category_name = category.get('category_name', '')
        
        # Process direct products in category
        for product in category.get('products', []):
            transformed_product = transform_product_to_gc_format(product, category_name)
            all_products.append(transformed_product)
        
        # Process products in subcategories
        for subcategory in category.get('subcategories', []):
            subcategory_name = subcategory.get('subcategory_name', '')
            
            for product in subcategory.get('products', []):
                transformed_product = transform_product_to_gc_format(product, category_name, subcategory_name)
                all_products.append(transformed_product)
    
    # Save the transformed catalogue
    with open('catalogue.json', 'w', encoding='utf-8') as f:
        json.dump(all_products, f, indent=2, ensure_ascii=False)
    
    logger.info(f"✅ Transformed catalogue.json to gc_product.json format")
    logger.info(f"📊 Total products: {len(all_products)}")
    
    # Generate summary
    categories = {}
    brands = set()
    
    for product in all_products:
        category = product.get('Category', 'Unknown')
        brand = product.get('Brand', '')
        
        categories[category] = categories.get(category, 0) + 1
        if brand:
            brands.add(brand)
    
    logger.info(f"📂 Categories: {len(categories)}")
    logger.info(f"🏷️ Brands: {len(brands)}")
    
    # Show sample products
    logger.info(f"\n✅ SAMPLE PRODUCTS (first 5):")
    for i, product in enumerate(all_products[:5]):
        title = product.get('Title', 'Unknown Product')
        category = product.get('Category', 'Unknown')
        brand = product.get('Brand', 'Unknown')
        logger.info(f"   {i+1}. {title} [{category}] - Brand: {brand}")
    
    return len(all_products)

def transform_product_to_gc_format(product, category_name, subcategory_name=""):
    """Transform a single product to gc_product.json format"""
    
    # Extract product name and create slug
    product_name = product.get('product_name', '')
    slug = create_slug(product_name)
    
    # Extract brand from product name (basic extraction)
    brand = extract_brand(product_name)
    
    # Calculate discount percentage
    mrp = product.get('mrp', 0)
    rate = product.get('rate', 0)
    discount_percentage = ""
    if mrp > 0 and rate > 0:
        discount_percentage = str(round(((mrp - rate) / mrp) * 100, 1))
    
    # Determine vegan status based on category and product name
    vegan_status = determine_vegan_status(product_name, category_name)
    
    # Create the transformed product in gc_product format
    transformed_product = {
        "Product_ID": product.get('product_id', ''),
        "Title": product_name,
        "Original_Product_Name": product_name,
        "Slug": slug,
        "Category": category_name,
        "Sub_Category": subcategory_name,
        "Short_Description": product_name,  # Use product name as short description
        "Detailed_Description": "",
        "Tags": f"{category_name}, {brand}".strip(', '),
        "Brand": brand,
        "Stock_Available": "Yes" if product.get('in_stock', True) else "No",
        "Minimum_Order_Quantity": "",
        "Maximum_Order_Quantity": "",
        "Sale_Price": str(rate) if rate > 0 else "",
        "Regular_Price": str(mrp) if mrp > 0 else "",
        "MRP": str(mrp) if mrp > 0 else "",
        "Rate": str(rate) if rate > 0 else "",
        "Shelf_Life": "",
        "Nutritional_Info": "",
        "Country_of_Origin": "India",  # Default to India
        "Vegan": vegan_status,
        "Cash_on_Delivery": "Available",
        "Images": "",  # No images in original catalogue
        "Product_URL": "",
        "Weight": extract_weight(product_name),
        "Material": "",
        "Manufacturer": "",
        "Supplier": "",
        "Item_Number": "",
        "Pack_Type": extract_pack_type(product_name),
        "Nature_of_Product": "",
        "Discount_Percentage": discount_percentage,
        "Match_Type": "Catalogue Product",
        "Match_Score": 100
    }
    
    return transformed_product

def create_slug(product_name):
    """Create a URL-friendly slug from product name"""
    if not product_name:
        return ""
    
    # Convert to lowercase and replace spaces/special chars with hyphens
    slug = re.sub(r'[^a-zA-Z0-9\s-]', '', product_name.lower())
    slug = re.sub(r'\s+', '-', slug)
    slug = re.sub(r'-+', '-', slug)
    return slug.strip('-')

def extract_brand(product_name):
    """Extract brand name from product name"""
    if not product_name:
        return ""
    
    # Common brand patterns
    brands = [
        'Cadbury', 'Nestle', 'Hersheys', 'Snickers', 'Bounty', 'Unibic', 'Britannia',
        'Parle', 'Haldiram', 'Bikaji', 'Tata', 'Red Label', 'Brooke Bond', 'Lipton',
        'Nescafe', 'Bru', 'Real', 'Tropicana', 'Paperboat', 'Appy Fizz', 'Revital',
        'Supradyn', 'Zincovit', 'Dabur', 'Patanjali', 'Himalaya', 'Colgate', 'Pepsodent',
        'Close Up', 'Sensodyne', 'Oral B', 'Ponds', 'Lakme', 'Loreal', 'Olay',
        'Fair Lovely', 'Gillette', 'Veet', 'Parachute', 'Bajaj', 'Clinic Plus',
        'Head Shoulders', 'Pantene', 'Sunsilk', 'Dove', 'Tresemme', 'Garnier',
        'Axe', 'Rexona', 'Fogg', 'Set Wet', 'Denim', 'Lux', 'Lifebuoy', 'Dettol',
        'Medimix', 'Santoor', 'Cinthol', 'Godrej', 'Harpic', 'Lizol', 'Colin',
        'Surf Excel', 'Ariel', 'Tide', 'Rin', 'Wheel', 'Vim', 'Pril', 'Comfort',
        'Johnson', 'Pampers', 'Huggies', 'Whisper', 'Stayfree', 'Carefree',
        'Amul', 'Mother Dairy', 'Britannia', 'Aashirvaad', 'Pillsbury', 'Fortune',
        'Saffola', 'Sundrop', 'Gemini', 'Madhur', 'Tata Salt', 'Annapurna'
    ]
    
    # Check for brand names at the beginning of product name
    words = product_name.split()
    for word in words[:2]:  # Check first two words
        for brand in brands:
            if brand.lower() in word.lower():
                return brand
    
    # If no brand found, use first word as potential brand
    if words:
        return words[0]
    
    return ""

def extract_weight(product_name):
    """Extract weight/size information from product name"""
    if not product_name:
        return ""
    
    # Look for weight patterns like "100g", "1kg", "500ml", "1L", etc.
    weight_patterns = [
        r'(\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l|ltr|litre))',
        r'(\d+(?:\.\d+)?\s*(?:KG|G|GM|ML|L|LTR|LITRE))'
    ]
    
    for pattern in weight_patterns:
        match = re.search(pattern, product_name, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    
    return ""

def extract_pack_type(product_name):
    """Extract pack type information from product name"""
    if not product_name:
        return ""
    
    pack_patterns = [
        r'(pk\d+|pack\d+|pouch|bottle|jar|tin|can|box|packet|bag)',
        r'(PK\d+|PACK\d+|POUCH|BOTTLE|JAR|TIN|CAN|BOX|PACKET|BAG)'
    ]
    
    for pattern in pack_patterns:
        match = re.search(pattern, product_name, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    
    return ""

def determine_vegan_status(product_name, category_name):
    """Determine if product is vegan based on name and category"""
    if not product_name:
        return "Unknown"
    
    # Non-vegan keywords
    non_vegan_keywords = [
        'milk', 'dairy', 'cheese', 'butter', 'cream', 'ghee', 'paneer',
        'egg', 'chicken', 'mutton', 'fish', 'meat', 'honey', 'gelatin'
    ]
    
    # Vegan-friendly categories
    vegan_categories = [
        'Tea', 'Coffee', 'Juices', 'Syrups', 'Health Supplements',
        'Face Care', 'Hair Care', 'Cleaning', 'Baby Care'
    ]
    
    product_lower = product_name.lower()
    category_lower = category_name.lower()
    
    # Check for non-vegan keywords
    if any(keyword in product_lower for keyword in non_vegan_keywords):
        return "No"
    
    # Check for vegan-friendly categories
    if any(veg_cat.lower() in category_lower for veg_cat in vegan_categories):
        return "Yes"
    
    # Default to unknown for other cases
    return "Unknown"

if __name__ == "__main__":
    print("🔄 Transforming catalogue.json to gc_product.json format...")
    
    try:
        total_products = transform_catalogue_to_gc_format()
        
        print("\n✅ Transformation completed successfully!")
        print(f"📦 Total products transformed: {total_products}")
        print("📁 File updated: catalogue.json")
        
    except Exception as e:
        print(f"❌ Error during transformation: {e}")
        import traceback
        traceback.print_exc()
