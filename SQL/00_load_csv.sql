CREATE OR REPLACE TABLE orders AS SELECT * FROM read_csv_auto(    'data/processed/orders_cleaned.csv', header = true);
CREATE OR REPLACE TABLE customers AS SELECT * FROM read_csv_auto(    'data/processed/customers_cleaned.csv', header = true );
CREATE OR REPLACE TABLE stores AS SELECT * FROM read_csv_auto(    'data/processed/stores_cleaned.csv', header = true );
CREATE OR REPLACE TABLE riders AS SELECT * FROM read_csv_auto(    'data/processed/riders_cleaned.csv', header = true );
CREATE OR REPLACE TABLE cost_rider_by_hour AS SELECT * FROM read_csv_auto(    'data/processed/cost_rider_by_hour.csv', header = true );
CREATE OR REPLACE TABLE experiment_cleaned AS SELECT * FROM read_csv_auto(    'data/processed/experiment_cleaned.csv', header = true );
