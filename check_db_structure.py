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

print('Available Tables:')
cursor.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename")
for row in cursor.fetchall()[:15]:
    print(f'  • {row[0]}')

print('\nAgents with Reports:')
cursor.execute('SELECT id, name FROM agents')
agents = cursor.fetchall()
for agent_id, agent_name in agents:
    cursor.execute('SELECT id, name FROM agent_reports WHERE agent_id = %s LIMIT 2', (agent_id,))
    reports = cursor.fetchall()
    print(f'\nAgent {agent_id}: {agent_name}')
    if reports:
        for report_id, report_name in reports:
            print(f'  • Report {report_id}: {report_name}')

cursor.close()
conn.close()
