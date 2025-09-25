import json
import pandas as pd

def analyze_images_in_catalogue():
    """Analyze the images field in the comprehensive catalogue"""
    
    print("Loading comprehensive catalogue...")
    
    # Load the JSON file
    with open('comprehensive_catalogue.json', 'r', encoding='utf-8') as f:
        products = json.load(f)
    
    print(f"Total products loaded: {len(products)}")
    
    # Analyze images
    products_with_images = 0
    products_without_images = 0
    products_with_empty_images = 0
    products_with_multiple_images = 0
    
    no_image_products = []
    image_stats = {
        'total_images': 0,
        'avg_images_per_product': 0,
        'max_images_in_single_product': 0,
        'min_images_in_single_product': float('inf')
    }
    
    for i, product in enumerate(products):
        product_name = product.get('Title', f'Product {i+1}')
        images = product.get('Images', '')
        
        # Check if images field exists and is not empty
        if not images or images.strip() == '':
            products_without_images += 1
            no_image_products.append({
                'Product_Name': product_name,
                'Category': product.get('Category', 'Unknown'),
                'Sub_Category': product.get('Sub_Category', 'Unknown'),
                'Match_Type': product.get('Match_Type', 'Unknown'),
                'Match_Score': product.get('Match_Score', 0)
            })
        else:
            products_with_images += 1
            
            # Count individual images (split by |)
            image_list = [img.strip() for img in images.split('|') if img.strip()]
            image_count = len(image_list)
            
            if image_count > 1:
                products_with_multiple_images += 1
            
            # Update stats
            image_stats['total_images'] += image_count
            image_stats['max_images_in_single_product'] = max(image_stats['max_images_in_single_product'], image_count)
            image_stats['min_images_in_single_product'] = min(image_stats['min_images_in_single_product'], image_count)
    
    # Calculate averages
    if products_with_images > 0:
        image_stats['avg_images_per_product'] = image_stats['total_images'] / products_with_images
    
    if image_stats['min_images_in_single_product'] == float('inf'):
        image_stats['min_images_in_single_product'] = 0
    
    # Generate detailed report
    print("\n" + "="*60)
    print("COMPREHENSIVE CATALOGUE - IMAGE ANALYSIS REPORT")
    print("="*60)
    print(f"📊 OVERALL STATISTICS:")
    print(f"   Total Products: {len(products)}")
    print(f"   Products WITH Images: {products_with_images} ({(products_with_images/len(products)*100):.1f}%)")
    print(f"   Products WITHOUT Images: {products_without_images} ({(products_without_images/len(products)*100):.1f}%)")
    print(f"   Products with Multiple Images: {products_with_multiple_images}")
    
    print(f"\n🖼️  IMAGE STATISTICS:")
    print(f"   Total Images Found: {image_stats['total_images']}")
    print(f"   Average Images per Product: {image_stats['avg_images_per_product']:.1f}")
    print(f"   Max Images in Single Product: {image_stats['max_images_in_single_product']}")
    print(f"   Min Images in Single Product: {image_stats['min_images_in_single_product']}")
    
    # Analyze products without images by category
    if no_image_products:
        print(f"\n❌ PRODUCTS WITHOUT IMAGES ({len(no_image_products)} products):")
        
        # Group by category
        category_counts = {}
        match_type_counts = {}
        
        for product in no_image_products:
            cat = product['Category']
            match_type = product['Match_Type']
            
            category_counts[cat] = category_counts.get(cat, 0) + 1
            match_type_counts[match_type] = match_type_counts.get(match_type, 0) + 1
        
        print(f"\n   By Category:")
        for category, count in sorted(category_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"     {category}: {count} products")
        
        print(f"\n   By Match Type:")
        for match_type, count in sorted(match_type_counts.items(), key=lambda x: x[1], reverse=True):
            print(f"     {match_type}: {count} products")
        
        # Show first 20 products without images
        print(f"\n   Sample Products Without Images (first 20):")
        for i, product in enumerate(no_image_products[:20]):
            print(f"     {i+1:2d}. {product['Product_Name']} [{product['Category']}] (Match: {product['Match_Type']}, Score: {product['Match_Score']})")
        
        if len(no_image_products) > 20:
            print(f"     ... and {len(no_image_products) - 20} more products")
    
    # Save detailed report to files
    report_data = {
        'summary': {
            'total_products': len(products),
            'products_with_images': products_with_images,
            'products_without_images': products_without_images,
            'products_with_multiple_images': products_with_multiple_images,
            'image_coverage_percentage': (products_with_images/len(products)*100),
            'image_statistics': image_stats
        },
        'products_without_images': no_image_products,
        'category_breakdown': category_counts if no_image_products else {},
        'match_type_breakdown': match_type_counts if no_image_products else {}
    }
    
    # Save to JSON
    with open('image_analysis_report.json', 'w', encoding='utf-8') as f:
        json.dump(report_data, f, indent=2, ensure_ascii=False)
    
    # Save products without images to CSV for easy review
    if no_image_products:
        df_no_images = pd.DataFrame(no_image_products)
        df_no_images.to_csv('products_without_images.csv', index=False)
        print(f"\n📄 FILES CREATED:")
        print(f"   1. image_analysis_report.json - Complete analysis")
        print(f"   2. products_without_images.csv - List of products without images")
    else:
        print(f"\n🎉 EXCELLENT! All products have images!")
    
    return report_data

if __name__ == "__main__":
    analyze_images_in_catalogue()
