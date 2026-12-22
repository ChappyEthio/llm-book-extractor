# LLM extraction results

| Metric | v1 | v2 |
|---|---|---|
| Model | openai/gpt-oss-120b | openai/gpt-oss-120b |
| Pages | 30 | 30 |
| title accuracy | 100% | 100% |
| category accuracy | 87% | 100% |
| upc accuracy | 100% | 100% |
| price_gbp accuracy | 100% | 100% |
| rating accuracy | 100% | 100% |
| in_stock accuracy | 100% | 100% |
| **All fields correct** | **87%** | **100%** |
| No valid answer | 0% | 0% |
| Avg attempts | 1.37 | 1.00 |
| Avg tokens | 1338 | 1191 |
| Avg seconds | 8.1 | 7.6 |

## Mistakes with prompt v1 (first 15)

- `book_008.html` category: expected `Default`, got `Books`
- `book_011.html` category: expected `Default`, got `Books`
- `book_016.html` category: expected `Music`, got `Books`
- `book_028.html` category: expected `Default`, got `Books`

## Mistakes with prompt v2 (first 15)

None.
