# Movie Analysis

## Link To [Dashboard](https://app.powerbi.com/view?r=eyJrIjoiZmZjNzdkMjAtOWNmYy00ZjE1LTgwMDYtM2E4NDdjMDI4MzcyIiwidCI6IjM0N2ZkODlmLTY5NmEtNDljYS05ZjhiLTk3MjRmNTc1MDQ3MSIsImMiOjl9&pageName=fc356c8d38038c9d0416)

## Data Pipeline

### 1. Data Collection — Web Scraping
Raw movie data was collected via **data parsing** using Python.
- Scraped movie metadata: titles, genres, cast, box office, ratings
- Sources: IMDb and box office databases
- Libraries used: `BeautifulSoup` / `Scrapy` / `Selenium` (укажи что использовал)

### 2. Feature Engineering — New Attributes
After collecting raw data, new attributes were calculated and added:

| Column | Description |
|--------|-------------|
| `Profit` | World Wide Sales − Budget |
| `ROI %` | (Profit / Budget) × 100 |
| `Running Time in Hour` | Runtime converted from minutes |
| `averageRating` | Merged from IMDb ratings data |
| `numVotes` | Number of IMDb user votes |

### 3. Data Cleaning
Raw data contained inconsistencies that were resolved:
- Removed duplicates and null values
- Standardized genre format from `['Action', 'Sci-Fi']` to normalized rows
- Parsed and formatted date columns
- Converted currency strings to numeric values
- Handled missing posters and unknown distributors

### 4. Data Normalization — Table Splitting
Original flat table was split into **5 relational tables**:

| Table | Rows | Description |
|-------|------|-------------|
| `Movies` | 972 | Main fact table with all film attributes |
| `Genres` | ~2,500 | One row per genre per movie |
| `Directors` | ~1,000 | One row per director per movie |
| `Stars` | ~4,000 | One row per actor per movie |
| `Countries` | ~1,200 | One row per country per movie |

This normalization enables proper **many-to-many relationships** in the Power BI data model and accurate aggregations by genre, actor, and country.
# Movie Analysis Dashboard — Power BI

An interactive Power BI dashboard for analyzing Hollywood movies, built with IMDb-style dark theme.

## Pages

### Page 1 — Executive Overview
High-level KPIs and trends across the entire dataset.
- Total Movies, Distributors, Average Runtime
- World Wide Sales by Genre (bar chart)
- Movies Released by Year (line chart)
- Genre Distribution (pie chart)
- Budget vs World Wide Sales (scatter plot)

### Page 2 — Movie Explorer
IMDb-style profile card for each movie.
- Movie poster (live from URL)
- Key metrics: Budget, Profit, Rating, License
- Genre tags, Description, Director, Release Year
- Domestic vs International Sales breakdown
- Profit gauge

### Page 3 — Financial Analysis
Deep dive into revenue and profitability.
- ROI % by Movie (bar chart)
- Budget → Domestic → International → Profit (waterfall chart)
- Distributor Shares (treemap)
- Most Profitable Companies (bar chart)
- License Distribution (pie chart)
- Budget vs ROI % (scatter plot)

### Page 4 — Talent Analysis
Directors, actors, and countries.
- Profit by Director (pie chart)
- Top Stars by Sales and Popularity
- Movies by Country (bar chart)
- Star Profile page with avg rating, genre breakdown, filmography

# Author
## Bakdaulet Zheksen
Built as a data analytics portfolio project using real fighter data from a fighting league website. For educational purposes only!
