import pandas as pd
import json
from fuzzywuzzy import fuzz
import numpy as np

def create_comprehensive_catalog():
    # Read all the files
    try:
        catalogue_df = pd.read_csv('catalogue.csv')
        print(f"✅ Loaded catalogue.csv")
    except FileNotFoundError:
        print("❌ Error: catalogue.csv not found!")
        return []
    
    try:
        final_complete_df = pd.read_csv('final_complete_merged_catalogue_20250925_141545.csv')
        print(f"✅ Loaded final_complete_merged_catalogue_20250925_141545.csv")
    except FileNotFoundError:
        print("⚠️ Warning: final_complete_merged_catalogue_20250925_141545.csv not found!")
        final_complete_df = pd.DataFrame()
    
    # Try to read batch_products_45.csv if it exists
    try:
        batch_45_df = pd.read_csv('batch_products_45.csv')
        print(f"✅ Loaded batch_products_45.csv")
    except FileNotFoundError:
        print("⚠️ Warning: batch_products_45.csv not found!")
        batch_45_df = pd.DataFrame()
    
    # Clean the catalogue data (remove empty rows and headers)
    catalogue_clean = []
    current_category = ""
    current_subcategory = ""
    
    for idx, row in catalogue_df.iterrows():
        # Skip completely empty rows
        if pd.isna(row).all():
            continue
            
        # Check if this is a category header
        if pd.notna(row.iloc[0]) and pd.isna(row.iloc[1]) and pd.isna(row.iloc[2]):
            if "Product Name" not in str(row.iloc[0]):
                current_category = str(row.iloc[0]).strip()
            continue
        
        # Check if this is a subcategory
        if pd.notna(row.iloc[0]) and pd.isna(row.iloc[1]) and pd.isna(row.iloc[2]) and current_category:
            if str(row.iloc[0]) not in ["Product Name", current_category]:
                current_subcategory = str(row.iloc[0]).strip()
            continue
        
        # Skip header rows
        if "Product Name" in str(row.iloc[0]) or "MRP" in str(row.iloc[1]):
            continue
        
        # Valid product row
        if pd.notna(row.iloc[0]) and pd.notna(row.iloc[1]) and pd.notna(row.iloc[2]):
            catalogue_clean.append({
                'Product Name': str(row.iloc[0]).strip(),
                'MRP': row.iloc[1],
                'Rate': row.iloc[2],
                'Category': current_category,
                'Sub-Category': current_subcategory
            })
    
    print(f"Found {len(catalogue_clean)} products in catalogue")
    
    # Function to find best match
    def find_best_match(product_name, search_df, threshold=70):
        if search_df.empty:
            return None, 0
        
        best_match = None
        best_score = 0
        
        # Search in multiple columns that might contain product names
        search_columns = ['Original_Product_Name', 'Title', 'Product Name']
        
        for col in search_columns:
            if col in search_df.columns:
                for idx, row in search_df.iterrows():
                    if pd.notna(row[col]):
                        score = fuzz.ratio(product_name.lower(), str(row[col]).lower())
                        if score > best_score and score >= threshold:
                            best_score = score
                            best_match = row
        
        return best_match, best_score
    
    # Create comprehensive product list
    comprehensive_products = []
    
    for product in catalogue_clean:
        product_name = product['Product Name']
        
        # First try to find in final_complete_df
        best_match, score = find_best_match(product_name, final_complete_df)
        
        # If not found in final_complete, try batch_45
        if best_match is None and not batch_45_df.empty:
            best_match, score = find_best_match(product_name, batch_45_df)
        
        # Create comprehensive product entry
        comprehensive_product = {
            'Product_ID': '',
            'Title': product_name,
            'Original_Product_Name': product_name,
            'Slug': product_name.lower().replace(' ', '-').replace('&', 'and'),
            'Category': product.get('Category', ''),
            'Sub_Category': product.get('Sub-Category', ''),
            'Short_Description': product_name,
            'Detailed_Description': '',
            'Tags': '',
            'Brand': '',
            'Stock_Available': 'Unknown',
            'Minimum_Order_Quantity': '',
            'Maximum_Order_Quantity': '',
            'Sale_Price': '',
            'Regular_Price': '',
            'MRP': product['MRP'],
            'Rate': product['Rate'],
            'Shelf_Life': '',
            'Nutritional_Info': '',
            'Country_of_Origin': 'India',
            'Vegan': 'Unknown',
            'Cash_on_Delivery': 'Available',
            'Images': '',
            'Product_URL': '',
            'Weight': '',
            'Material': '',
            'Manufacturer': '',
            'Supplier': '',
            'Item_Number': '',
            'Pack_Type': '',
            'Nature_of_Product': '',
            'Discount_Percentage': '',
            'Match_Type': 'No Match' if best_match is None else 'Matched',
            'Match_Score': score
        }
        
        # If match found, update with detailed information
        if best_match is not None:
            # Update fields from matched product
            field_mappings = {
                'Product ID': 'Product_ID',
                'Title': 'Title',
                'Slug': 'Slug',
                'Short Description': 'Short_Description',
                'Detailed Description': 'Detailed_Description',
                'Tags': 'Tags',
                'Brand': 'Brand',
                'Stock Available': 'Stock_Available',
                'Minimum Order Quantity': 'Minimum_Order_Quantity',
                'Maximum Order Quantity': 'Maximum_Order_Quantity',
                'Sale Price': 'Sale_Price',
                'Regular Price': 'Regular_Price',
                'Shelf Life': 'Shelf_Life',
                'Nutritional Info': 'Nutritional_Info',
                'Country of Origin': 'Country_of_Origin',
                'Vegan': 'Vegan',
                'Cash on Delivery': 'Cash_on_Delivery',
                'Images': 'Images',
                'Product URL': 'Product_URL',
                'Weight': 'Weight',
                'Material': 'Material',
                'Manufacturer': 'Manufacturer',
                'Supplier': 'Supplier',
                'Item Number': 'Item_Number',
                'Pack Type': 'Pack_Type',
                'Nature of Product': 'Nature_of_Product',
                'Discount Percentage': 'Discount_Percentage'
            }
            
            for source_field, target_field in field_mappings.items():
                if source_field in best_match and pd.notna(best_match[source_field]):
                    comprehensive_product[target_field] = best_match[source_field]
            
            # Calculate discount percentage if not available
            if not comprehensive_product['Discount_Percentage'] and comprehensive_product['Sale_Price']:
                try:
                    sale_price = float(comprehensive_product['Sale_Price'])
                    regular_price = float(comprehensive_product['Regular_Price']) if comprehensive_product['Regular_Price'] else float(comprehensive_product['MRP'])
                    if regular_price > 0:
                        discount = ((regular_price - sale_price) / regular_price) * 100
                        comprehensive_product['Discount_Percentage'] = round(discount, 2)
                except:
                    pass
        
        comprehensive_products.append(comprehensive_product)
    
    return comprehensive_products

def save_to_json(products, filename='comprehensive_catalogue.json'):
    """Save products to JSON file"""
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(products, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(products)} products to {filename}")

def save_to_csv(products, filename='comprehensive_catalogue.csv'):
    """Save products to CSV file"""
    df = pd.DataFrame(products)
    df.to_csv(filename, index=False)
    print(f"Saved {len(products)} products to {filename}")

def generate_summary_report(products):
    """Generate a summary report"""
    total_products = len(products)
    matched_products = len([p for p in products if p['Match_Type'] == 'Matched'])
    unmatched_products = total_products - matched_products
    
    categories = {}
    for product in products:
        cat = product['Category']
        if cat in categories:
            categories[cat] += 1
        else:
            categories[cat] = 1
    
    print("\n" + "="*50)
    print("COMPREHENSIVE CATALOGUE SUMMARY REPORT")
    print("="*50)
    print(f"Total Products: {total_products}")
    print(f"Matched Products: {matched_products}")
    print(f"Unmatched Products: {unmatched_products}")
    print(f"Match Rate: {(matched_products/total_products)*100:.2f}%")
    print("\nProducts by Category:")
    for category, count in categories.items():
        print(f"  {category}: {count}")
    
    # High-quality matches (score > 90)
    high_quality_matches = len([p for p in products if p['Match_Score'] > 90])
    print(f"\nHigh Quality Matches (>90% similarity): {high_quality_matches}")
    
    return {
        'total_products': total_products,
        'matched_products': matched_products,
        'unmatched_products': unmatched_products,
        'match_rate': (matched_products/total_products)*100,
        'categories': categories,
        'high_quality_matches': high_quality_matches
    }

# Main execution
if __name__ == "__main__":
    print("Creating comprehensive catalogue...")
    
    # Create comprehensive product list
    products = create_comprehensive_catalog()
    
    # Save to JSON
    save_to_json(products, 'comprehensive_catalogue.json')
    
    # Save to CSV for verification
    save_to_csv(products, 'comprehensive_catalogue.csv')
    
    # Generate summary report
    summary = generate_summary_report(products)
    
    # Save summary to JSON
    with open('catalogue_summary.json', 'w') as f:
        json.dump(summary, f, indent=2)
    
    print("\nFiles created:")
    print("1. comprehensive_catalogue.json - Main product catalogue")
    print("2. comprehensive_catalogue.csv - CSV version for verification")
    print("3. catalogue_summary.json - Summary statistics")