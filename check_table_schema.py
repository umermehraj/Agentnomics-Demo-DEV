#!/usr/bin/env python
import os
from dotenv import load_dotenv
load_dotenv()
import psycopg2

DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

conn = psycopg2.connect(
    host=DB_HOST,
    port=DB_PORT,
    user=DB_USER,
    password=DB_PASSWORD,
    database=DB_NAME
)
cursor = conn.cursor()

print('Sample Tables for Query Testing:\n')

# Check caqs table (has data)
cursor.execute('SELECT column_name FROM information_schema.columns WHERE table_name = %s', ('caqs',))
cols = [row[0] for row in cursor.fetchall()]
print(f'✅ Table "caqs" columns: {", ".join(cols[:5])}...')

cursor.execute('SELECT COUNT(*) FROM caqs')
count = cursor.fetchone()[0]
print(f'   {count} rows available\n')

# Check data_q1_2025_sales table
cursor.execute('SELECT column_name FROM information_schema.columns WHERE table_name = %s', ('data_q1_2025_sales',))
cols = [row[0] for row in cursor.fetchall()]
if cols:
    print(f'✅ Table "data_q1_2025_sales" columns: {", ".join(cols[:5])}...')
    cursor.execute('SELECT COUNT(*) FROM data_q1_2025_sales')
    count = cursor.fetchone()[0]
    print(f'   {count} rows available\n')

# Check data_q2_2025_sales table
cursor.execute('SELECT column_name FROM information_schema.columns WHERE table_name = %s', ('data_q2_2025_sales',))
cols = [row[0] for row in cursor.fetchall()]
if cols:
    print(f'✅ Table "data_q2_2025_sales" columns: {", ".join(cols[:5])}...')
    cursor.execute('SELECT COUNT(*) FROM data_q2_2025_sales')
    count = cursor.fetchone()[0]
    print(f'   {count} rows available\n')

print('\nRECOMMENDED TEST QUERY:')
print('  table_name: "caqs"')
print('  question: "What are the unique caqs?"')

cursor.close()
conn.close()
