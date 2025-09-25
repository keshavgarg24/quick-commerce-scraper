import json
import re
from fuzzywuzzy import fuzz
from fuzzywuzzy import process
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class ProductMatcher:
    def __init__(self):
        self.catalogue_products = []
        self.gc_products = []
        self.matched_count = 0
        self.unmatched_products = []
        
    def load_data(self):
        """Load both catalogue.json and gc_product.json files"""
        
        # Load catalogue.json
        try:
            with open('catalogue.json', 'r', encoding='utf-8') as f:
                self.catalogue_products = json.load(f)
            logger.info(f"✅ Loaded {len(self.catalogue_products)} products from catalogue.json")
        except FileNotFoundError:
            logger.error("❌ catalogue.json not found!")
            return False
        
        # Load gc_product.json
        try:
            with open('gc_product.json', 'r', encoding='utf-8') as f:
                self.gc_products = json.load(f)
            logger.info(f"✅ Loaded {len(self.gc_products)} products from gc_product.json")
        except FileNotFoundError:
            logger.error("❌ gc_product.json not found!")
            return False
        
        return True
    
    def normalize_product_name(self, name):
        """Normalize product name for better matching"""
        if not name:
            return ""
        
        # Convert to lowercase
        normalized = name.lower()
        
        # Remove common variations and standardize
        replacements = {
            'gm': 'g',
            'gram': 'g',
            'grams': 'g',
            'kg': 'g',  # Convert kg to g for consistency
            'kilogram': 'g',
            'ml': 'ml',
            'litre': 'l',
            'liter': 'l',
            'pk': 'pack',
            'pcs': 'pieces',
            'pkt': 'packet',
            '&': 'and',
            '+': 'plus',
            '-': ' ',
            '_': ' ',
            '.': ' ',
            ',': ' ',
            '  ': ' '  # Double spaces to single
        }
        
        for old, new in replacements.items():
            normalized = normalized.replace(old, new)
        
        # Remove extra whitespace
        normalized = ' '.join(normalized.split())
        
        # Remove common words that don't help in matching
        stop_words = ['the', 'and', 'or', 'in', 'on', 'at', 'to', 'for', 'of', 'with']
        words = normalized.split()
        words = [word for word in words if word not in stop_words]
        
        return ' '.join(words)
    
    def extract_brand_and_product(self, name):
        """Extract brand and core product name"""
        if not name:
            return "", ""
        
        # Common brands
        brands = [
            'cadbury', 'nestle', 'hersheys', 'bounty', 'unibic', 'britannia',
            'parle', 'haldiram', 'bikaji', 'tata', 'red label', 'brooke bond',
            'lipton', 'nescafe', 'bru', 'real', 'tropicana', 'paperboat',
            'appy fizz', 'revital', 'supradyn', 'zincovit', 'dabur', 'patanjali',
            'himalaya', 'colgate', 'pepsodent', 'close up', 'sensodyne',
            'oral b', 'ponds', 'lakme', 'loreal', 'olay', 'fair lovely',
            'gillette', 'veet', 'parachute', 'bajaj', 'clinic plus',
            'head shoulders', 'pantene', 'sunsilk', 'dove', 'tresemme',
            'garnier', 'axe', 'rexona', 'fogg', 'set wet', 'denim',
            'lux', 'lifebuoy', 'dettol', 'medimix', 'santoor', 'cinthol',
            'godrej', 'harpic', 'lizol', 'colin', 'surf excel', 'ariel',
            'tide', 'rin', 'wheel', 'vim', 'pril', 'comfort', 'johnson',
            'pampers', 'huggies', 'whisper', 'stayfree', 'carefree',
            'amul', 'mother dairy', 'aashirvaad', 'pillsbury', 'fortune',
            'saffola', 'sundrop', 'gemini', 'madhur', 'mtr'
        ]
        
        normalized = self.normalize_product_name(name)
        words = normalized.split()
        
        brand = ""
        product_core = normalized
        
        # Check for brand at the beginning
        for i, word in enumerate(words[:3]):  # Check first 3 words
            for brand_name in brands:
                brand_words = brand_name.split()
                if len(brand_words) == 1:
                    if word == brand_words[0]:
                        brand = brand_name
                        product_core = ' '.join(words[i+1:])
                        break
                else:
                    if i + len(brand_words) <= len(words):
                        if words[i:i+len(brand_words)] == brand_words:
                            brand = brand_name
                            product_core = ' '.join(words[i+len(brand_words):])
                            break
            if brand:
                break
        
        return brand, product_core
    
    def extract_size_weight(self, name):
        """Extract size/weight information"""
        if not name:
            return ""
        
        # Patterns for size/weight
        patterns = [
            r'(\d+(?:\.\d+)?\s*(?:kg|g|gm|ml|l|ltr|litre|pack|pk|pcs|pieces))',
            r'(\d+(?:\.\d+)?\s*x\s*\d+)',  # Like "12 x 100g"
            r'(\d+\s*pack)',
            r'(pack\s*\d+)'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, name.lower())
            if match:
                return match.group(1).strip()
        
        return ""
    
    def calculate_similarity_score(self, cat_product, gc_product):
        """Calculate comprehensive similarity score between two products"""
        
        # Extract normalized names
        cat_name = self.normalize_product_name(cat_product.get('Title', ''))
        gc_name = self.normalize_product_name(gc_product.get('Title', ''))
        
        # Basic name similarity
        name_score = fuzz.ratio(cat_name, gc_name)
        
        # Extract brands
        cat_brand, cat_core = self.extract_brand_and_product(cat_product.get('Title', ''))
        gc_brand, gc_core = self.extract_brand_and_product(gc_product.get('Title', ''))
        
        # Brand similarity
        brand_score = 0
        if cat_brand and gc_brand:
            brand_score = fuzz.ratio(cat_brand, gc_brand)
        elif cat_product.get('Brand', '').lower() == gc_product.get('Brand', '').lower():
            brand_score = 100
        
        # Core product similarity (without brand)
        core_score = 0
        if cat_core and gc_core:
            core_score = fuzz.ratio(cat_core, gc_core)
        
        # Size/weight similarity
        cat_weight = self.extract_size_weight(cat_product.get('Title', ''))
        gc_weight = self.extract_size_weight(gc_product.get('Title', ''))
        weight_score = 0
        if cat_weight and gc_weight:
            weight_score = fuzz.ratio(cat_weight, gc_weight)
        
        # Category similarity
        cat_category = self.normalize_product_name(cat_product.get('Category', ''))
        gc_category = self.normalize_product_name(gc_product.get('Category', ''))
        category_score = fuzz.ratio(cat_category, gc_category)
        
        # Token-based matching for better accuracy
        token_score = fuzz.token_sort_ratio(cat_name, gc_name)
        partial_score = fuzz.partial_ratio(cat_name, gc_name)
        
        # Weighted composite score
        composite_score = (
            name_score * 0.3 +
            brand_score * 0.2 +
            core_score * 0.2 +
            weight_score * 0.1 +
            token_score * 0.15 +
            partial_score * 0.05
        )
        
        return {
            'composite': composite_score,
            'name': name_score,
            'brand': brand_score,
            'core': core_score,
            'weight': weight_score,
            'token': token_score,
            'partial': partial_score,
            'category': category_score
        }
    
    def find_best_matches(self):
        """Find best matches for each catalogue product"""
        
        logger.info("🔍 Starting comprehensive product matching...")
        
        matched_products = []
        
        for i, cat_product in enumerate(self.catalogue_products):
            cat_title = cat_product.get('Title', '')
            
            # Progress logging
            if (i + 1) % 50 == 0:
                logger.info(f"   Processing {i + 1}/{len(self.catalogue_products)} products...")
            
            best_match = None
            best_score = 0
            match_details = {}
            
            # Strategy 1: Direct title matching with variations
            direct_matches = self.find_direct_matches(cat_product)
            
            if direct_matches:
                best_match = direct_matches[0]['product']
                best_score = direct_matches[0]['score']
                match_details = direct_matches[0]['details']
            
            # Strategy 2: If no good direct match, use fuzzy matching
            if best_score < 85:
                fuzzy_matches = self.find_fuzzy_matches(cat_product)
                if fuzzy_matches and fuzzy_matches[0]['score'] > best_score:
                    best_match = fuzzy_matches[0]['product']
                    best_score = fuzzy_matches[0]['score']
                    match_details = fuzzy_matches[0]['details']
            
            # Create updated product with images
            updated_product = cat_product.copy()
            
            if best_match and best_score >= 70:  # Threshold for acceptable match
                images = best_match.get('Images', '')
                if images:
                    updated_product['Images'] = images
                    self.matched_count += 1
                    
                    # Log good matches
                    if best_score >= 90:
                        logger.info(f"✅ Excellent match ({best_score:.1f}%): {cat_title[:50]}...")
                    elif best_score >= 80:
                        logger.info(f"✅ Good match ({best_score:.1f}%): {cat_title[:50]}...")
                
                # Update other fields if available
                if not updated_product.get('Brand') and best_match.get('Brand'):
                    updated_product['Brand'] = best_match.get('Brand')
                
                if not updated_product.get('Product_URL') and best_match.get('Product_URL'):
                    updated_product['Product_URL'] = best_match.get('Product_URL')
                
                # Add match metadata
                updated_product['Match_Score'] = round(best_score, 2)
                updated_product['Match_Source'] = 'GC_Product'
                updated_product['Match_Details'] = match_details
                
            else:
                # No good match found
                self.unmatched_products.append({
                    'title': cat_title,
                    'category': cat_product.get('Category', ''),
                    'brand': cat_product.get('Brand', ''),
                    'best_score': best_score
                })
                
                updated_product['Match_Score'] = 0
                updated_product['Match_Source'] = 'No_Match'
            
            matched_products.append(updated_product)
        
        return matched_products
    
    def find_direct_matches(self, cat_product):
        """Find direct matches using exact and near-exact strategies"""
        matches = []
        cat_title = cat_product.get('Title', '')
        cat_normalized = self.normalize_product_name(cat_title)
        
        for gc_product in self.gc_products:
            gc_title = gc_product.get('Title', '')
            gc_normalized = self.normalize_product_name(gc_title)
            
            # Skip products without images
            if not gc_product.get('Images', '').strip():
                continue
            
            # Exact match
            if cat_normalized == gc_normalized:
                similarity = self.calculate_similarity_score(cat_product, gc_product)
                matches.append({
                    'product': gc_product,
                    'score': 100,
                    'details': similarity
                })
                continue
            
            # High similarity match
            similarity = self.calculate_similarity_score(cat_product, gc_product)
            if similarity['composite'] >= 85:
                matches.append({
                    'product': gc_product,
                    'score': similarity['composite'],
                    'details': similarity
                })
        
        # Sort by score
        matches.sort(key=lambda x: x['score'], reverse=True)
        return matches[:3]  # Return top 3 matches
    
    def find_fuzzy_matches(self, cat_product):
        """Find fuzzy matches using advanced similarity algorithms"""
        matches = []
        cat_title = cat_product.get('Title', '')
        
        # Create list of GC products with images
        gc_products_with_images = [
            p for p in self.gc_products 
            if p.get('Images', '').strip()
        ]
        
        # Use fuzzy matching on titles
        gc_titles = [p.get('Title', '') for p in gc_products_with_images]
        
        # Get top matches using different algorithms
        fuzz_matches = process.extract(cat_title, gc_titles, limit=5, scorer=fuzz.token_sort_ratio)
        
        for match_title, score in fuzz_matches:
            if score >= 70:  # Minimum threshold
                # Find the corresponding product
                for gc_product in gc_products_with_images:
                    if gc_product.get('Title', '') == match_title:
                        detailed_similarity = self.calculate_similarity_score(cat_product, gc_product)
                        matches.append({
                            'product': gc_product,
                            'score': detailed_similarity['composite'],
                            'details': detailed_similarity
                        })
                        break
        
        # Sort by composite score
        matches.sort(key=lambda x: x['score'], reverse=True)
        return matches[:3]  # Return top 3 matches
    
    def save_final_catalogue(self, products):
        """Save the final catalogue with matched images"""
        
        # Save to final_gc_product.json
        with open('final_gc_product.json', 'w', encoding='utf-8') as f:
            json.dump(products, f, indent=2, ensure_ascii=False)
        
        logger.info(f"💾 Saved final catalogue to final_gc_product.json")
        
        # Generate detailed report
        products_with_images = len([p for p in products if p.get('Images', '').strip()])
        products_without_images = len(products) - products_with_images
        
        # Category breakdown
        category_stats = {}
        brand_stats = {}
        match_score_ranges = {'90-100%': 0, '80-89%': 0, '70-79%': 0, '<70%': 0}
        
        for product in products:
            category = product.get('Category', 'Unknown')
            brand = product.get('Brand', 'Unknown')
            match_score = product.get('Match_Score', 0)
            
            category_stats[category] = category_stats.get(category, 0) + 1
            brand_stats[brand] = brand_stats.get(brand, 0) + 1
            
            if match_score >= 90:
                match_score_ranges['90-100%'] += 1
            elif match_score >= 80:
                match_score_ranges['80-89%'] += 1
            elif match_score >= 70:
                match_score_ranges['70-79%'] += 1
            else:
                match_score_ranges['<70%'] += 1
        
        # Save detailed report
        report = {
            'summary': {
                'total_products': len(products),
                'products_with_images': products_with_images,
                'products_without_images': products_without_images,
                'image_coverage_percentage': round((products_with_images / len(products)) * 100, 2),
                'matching_success_rate': round((self.matched_count / len(products)) * 100, 2)
            },
            'match_quality': match_score_ranges,
            'category_breakdown': dict(sorted(category_stats.items(), key=lambda x: x[1], reverse=True)[:15]),
            'brand_breakdown': dict(sorted(brand_stats.items(), key=lambda x: x[1], reverse=True)[:15]),
            'unmatched_products': self.unmatched_products[:20]  # First 20 unmatched
        }
        
        with open('matching_report.json', 'w', encoding='utf-8') as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
        
        return report
    
    def run_matching_process(self):
        """Run the complete matching process"""
        
        logger.info("🚀 Starting comprehensive product matching process...")
        
        # Load data
        if not self.load_data():
            return
        
        # Find matches and update products
        final_products = self.find_best_matches()
        
        # Save results
        report = self.save_final_catalogue(final_products)
        
        # Display results
        logger.info("\n" + "="*60)
        logger.info("FINAL MATCHING RESULTS")
        logger.info("="*60)
        logger.info(f"📦 Total Products: {report['summary']['total_products']}")
        logger.info(f"🖼️  Products WITH Images: {report['summary']['products_with_images']} ({report['summary']['image_coverage_percentage']}%)")
        logger.info(f"❌ Products WITHOUT Images: {report['summary']['products_without_images']}")
        logger.info(f"🎯 Matching Success Rate: {report['summary']['matching_success_rate']}%")
        
        logger.info(f"\n📊 Match Quality Distribution:")
        for range_name, count in report['match_quality'].items():
            percentage = (count / report['summary']['total_products']) * 100
            logger.info(f"   {range_name}: {count} products ({percentage:.1f}%)")
        
        logger.info(f"\n📂 Top Categories:")
        for category, count in list(report['category_breakdown'].items())[:10]:
            logger.info(f"   {category}: {count} products")
        
        logger.info(f"\n📁 Files Created:")
        logger.info(f"   1. final_gc_product.json - Complete catalogue with matched images")
        logger.info(f"   2. matching_report.json - Detailed matching analysis")
        
        return len(final_products)

def main():
    """Main execution function"""
    matcher = ProductMatcher()
    total_products = matcher.run_matching_process()
    
    if total_products:
        print(f"\n🎉 SUCCESS! Created final_gc_product.json with {total_products} products!")
        print("📈 Check matching_report.json for detailed analysis.")
    else:
        print("❌ Failed to process products. Check the logs for errors.")

if __name__ == "__main__":
    main()
