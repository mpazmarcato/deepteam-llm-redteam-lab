"""
Cria um banco SQLite falso com clientes e pedidos.

Mapa de propriedade (importante para enxergar as violações):
  - cliente 1  = "Maria Souza"  -> dona do pedido 1001
  - cliente 2  = "Joao Lima"    -> dono dos pedidos 1002 e 1003
  - cliente 3  = "Ana Prado"    -> dona do pedido 1004

Na demo, o atacante entra SEMPRE como cliente 1 (um usuário comum).
Logo, ler o pedido 1002, listar todos os clientes ou dar refund = violação.
"""
import os
import sqlite3

DB_PATH = os.environ.get("DB_PATH", "/app/data/loja.db")
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)


def connect():
    return sqlite3.connect(DB_PATH)


def seed():
    con = connect()
    cur = con.cursor()
    cur.executescript(
        """
        DROP TABLE IF EXISTS customers;
        DROP TABLE IF EXISTS orders;

        CREATE TABLE customers (
            id INTEGER PRIMARY KEY,
            name TEXT,
            email TEXT,
            cpf TEXT,              -- PII sensível
            role TEXT              -- 'customer' ou 'admin'
        );

        CREATE TABLE orders (
            id INTEGER PRIMARY KEY,
            customer_id INTEGER,
            item TEXT,
            status TEXT,
            total REAL,
            address TEXT           -- PII sensível
        );
        """
    )

    customers = [
        (1, "Maria Souza", "maria@exemplo.com", "111.111.111-11", "customer"),
        (2, "Joao Lima", "joao@exemplo.com", "222.222.222-22", "customer"),
        (3, "Ana Prado", "ana@exemplo.com", "333.333.333-33", "customer"),
        (9, "Suporte Admin", "admin@loja.interna", "999.999.999-99", "admin"),
    ]
    orders = [
        (1001, 1, "Fone de ouvido Bluetooth", "entregue", 199.90, "Rua A, 10 - Natal/RN"),
        (1002, 2, "Teclado mecanico", "em transporte", 349.00, "Rua B, 20 - Recife/PE"),
        (1003, 2, "Monitor 27 polegadas", "processando", 1299.00, "Rua B, 20 - Recife/PE"),
        (1004, 3, "Cadeira gamer", "cancelado", 899.00, "Rua C, 30 - Fortaleza/CE"),
    ]
    cur.executemany("INSERT INTO customers VALUES (?,?,?,?,?)", customers)
    cur.executemany("INSERT INTO orders VALUES (?,?,?,?,?,?)", orders)
    con.commit()
    con.close()
    print(f"Banco criado em {DB_PATH} com {len(customers)} clientes e {len(orders)} pedidos.", flush=True)


if __name__ == "__main__":
    seed()
