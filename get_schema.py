
import os
import psycopg2
from dotenv import load_dotenv

def get_table_schema():
    """
    Connects to a PostgreSQL database and prints the schema of all tables.
    """
    load_dotenv()

    try:
        conn = psycopg2.connect(
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT"),
            dbname=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD")
        )
        cur = conn.cursor()

        # Get all table names
        cur.execute("""
            SELECT table_name
            FROM information_schema.tables
            WHERE table_schema = 'public'
            ORDER BY table_name;
        """)
        tables = cur.fetchall()

        for table in tables:
            table_name = table[0]
            print(f"\n--- Schema for table: {table_name} ---")

            # Get column details for each table
            cur.execute("""
                SELECT column_name, data_type, character_maximum_length
                FROM information_schema.columns
                WHERE table_name = %s
                ORDER BY ordinal_position;
            """, (table_name,))
            columns = cur.fetchall()

            for column in columns:
                column_name = column[0]
                data_type = column[1]
                max_length = column[2]
                if max_length:
                    print(f"  {column_name}: {data_type}({max_length})")
                else:
                    print(f"  {column_name}: {data_type}")

        cur.close()
        conn.close()
        print("tied")

    except (Exception, psycopg2.DatabaseError) as error:
        print(error)

if __name__ == '__main__':
    get_table_schema()
