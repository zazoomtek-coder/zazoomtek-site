"""Regression tests for Google Product review structured data."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from seo import article_schema


class ProductReviewSchemaTests(unittest.TestCase):
    def test_tech_review_links_product_to_review(self):
        row = {
            "category": "recensioni-tech",
            "title": "Insta360 Luna Pro | Recensione completa",
            "author": "Beppe",
            "score": "8.8",
            "body": ["Recensione completa della videocamera Insta360 Luna Pro."],
        }
        schema = article_schema(
            row,
            "https://zazoomtek.it/recensioni/insta360-luna-pro-videocamera-gimbal-8k-ottica-leica",
            "Recensione della Insta360 Luna Pro.",
            "https://zazoomtek.it/assets/example.jpg",
        )
        self.assertEqual(schema["@context"], "https://schema.org")
        graph = schema["@graph"]
        article = next(node for node in graph if node.get("@type") == "Article")
        product = next(node for node in graph if node.get("@type") == "Product")
        review = product["review"]
        self.assertEqual(product["name"], "Insta360 Luna Pro")
        self.assertEqual(article["headline"], row["title"])
        self.assertEqual(review["itemReviewed"]["@id"], product["@id"])
        self.assertEqual(review["reviewRating"]["ratingValue"], 8.8)
        self.assertEqual(review["reviewRating"]["bestRating"], 10)
        self.assertEqual(review["author"]["name"], "Beppe")
        self.assertNotIn("offers", product)
        self.assertNotIn("aggregateRating", product)


if __name__ == "__main__":
    unittest.main()
