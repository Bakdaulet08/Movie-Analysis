# Which movies and genres get the highest ratings?

## Problem
What do the best-rated films have in common: genre, decade, country, director, runtime? I wanted to see which of these actually separate highly rated movies from the rest, and which ones are only a myth.

## Data
Top-500 movie list from Kinopoisk (scraped, CSV). 500 rows x 16 columns; 46 rows were scraping errors (captcha pages), so 454 movies x 19 columns remained after cleaning and feature creation.

## Process
1. Loaded the file and checked shape, types, missing values and duplicates; found and removed 46 broken rows.
2. Cleaned the data: fixed types, removed years from titles, converted genres from text to a list and exploded them into a separate table, translated genres and countries, set a wrong 10-minute runtime to missing.
3. Created features: decade, runtime group, rating band, number of genres, country group.
4. Analysed ratings with pandas (groupby, pivot_table, corr) by genre, decade, country, director and actor, and fitted a simple OLS regression.
5. Saved the tables to SQLite and wrote 8 queries (WHERE, GROUP BY + HAVING, JOIN, CTE, window function, CASE WHEN, subquery).

## Tools
Python (pandas, NumPy, matplotlib, seaborn, statsmodels), SQLite, Jupyter Notebook.

## Visuals
![Genres: number of movies and average rating](charts/genres.png)
![Movies and average rating by decade](charts/decades.png)

## Key insight
Genre barely matters: Drama is the biggest genre (296 of 454 movies) and its average rating (8.08) is almost the same as the overall 8.06.

## Data ethics
The data comes from Kinopoisk and is used only for study and portfolio purposes; it has no personal data except public names of directors and actors, and I don't use posters or photos.

## What I learned
- pandas (intermediate): cleaning messy scraped data, explode, groupby, pivot_table.
- SQL (beginner/intermediate): JOIN, CTE and window functions on a small SQLite database.
- Honest limit: my original plan was about box office money, but the file I had had no budget or sales columns, so I changed the question to ratings. The list only contains highly rated films, so the model explains very little (R-squared = 0.076).
