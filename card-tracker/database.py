import sqlite3
import os
from datetime import datetime, timedelta
import random

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "cards.db")


def init_db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with sqlite3.connect(DB_PATH) as conn:
        conn.executescript('''
            CREATE TABLE IF NOT EXISTS cards (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                game TEXT NOT NULL CHECK(game IN ('pokemon', 'onepiece')),
                rarity TEXT DEFAULT '',
                set_name TEXT DEFAULT '',
                created_at TEXT DEFAULT (datetime('now', 'localtime')),
                UNIQUE(name, game)
            );
            CREATE TABLE IF NOT EXISTS prices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                card_id INTEGER NOT NULL,
                price INTEGER NOT NULL,
                source TEXT DEFAULT 'manual',
                recorded_at TEXT DEFAULT (datetime('now', 'localtime')),
                FOREIGN KEY (card_id) REFERENCES cards(id)
            );
        ''')


def _upsert_card(conn, name, game, rarity='', set_name=''):
    conn.execute(
        'INSERT OR IGNORE INTO cards (name, game, rarity, set_name) VALUES (?, ?, ?, ?)',
        (name, game, rarity, set_name)
    )
    return conn.execute('SELECT id FROM cards WHERE name=? AND game=?', (name, game)).fetchone()[0]


def add_card_price(name, game, price, rarity='', set_name='', source='manual'):
    with sqlite3.connect(DB_PATH) as conn:
        card_id = _upsert_card(conn, name, game, rarity, set_name)
        conn.execute(
            'INSERT INTO prices (card_id, price, source) VALUES (?, ?, ?)',
            (card_id, price, source)
        )


def get_cards_with_latest_price(game='all'):
    params = []
    game_filter = ''
    if game != 'all':
        game_filter = 'AND c.game = ?'
        params.append(game)

    sql = f'''
        SELECT
            c.id, c.name, c.game, c.rarity, c.set_name,
            p.price AS latest_price, p.source, p.recorded_at AS last_updated
        FROM cards c
        JOIN prices p ON p.card_id = c.id
        WHERE p.id = (
            SELECT id FROM prices WHERE card_id = c.id ORDER BY id DESC LIMIT 1
        )
        {game_filter}
        ORDER BY p.price DESC
    '''
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            prev = conn.execute(
                'SELECT price FROM prices WHERE card_id=? AND id < (SELECT MAX(id) FROM prices WHERE card_id=?) ORDER BY id DESC LIMIT 1',
                (d['id'], d['id'])
            ).fetchone()
            d['prev_price'] = prev[0] if prev else None
            result.append(d)
        return result


def get_price_history(card_id, limit=90):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            'SELECT price, source, recorded_at FROM prices WHERE card_id=? ORDER BY id ASC LIMIT ?',
            (card_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]


def get_last_updated():
    with sqlite3.connect(DB_PATH) as conn:
        return conn.execute('SELECT MAX(recorded_at) FROM prices').fetchone()[0]


def get_stats():
    with sqlite3.connect(DB_PATH) as conn:
        total = conn.execute('SELECT COUNT(*) FROM cards').fetchone()[0]
        pokemon = conn.execute("SELECT COUNT(*) FROM cards WHERE game='pokemon'").fetchone()[0]
        onepiece = conn.execute("SELECT COUNT(*) FROM cards WHERE game='onepiece'").fetchone()[0]

        def top_card(game):
            row = conn.execute(f'''
                SELECT c.name, p.price FROM cards c
                JOIN prices p ON p.card_id = c.id
                WHERE c.game=? AND p.id=(SELECT id FROM prices WHERE card_id=c.id ORDER BY id DESC LIMIT 1)
                ORDER BY p.price DESC LIMIT 1
            ''', (game,)).fetchone()
            return {'name': row[0], 'price': row[1]} if row else None

        return {
            'total': total,
            'pokemon': pokemon,
            'onepiece': onepiece,
            'top_pokemon': top_card('pokemon'),
            'top_onepiece': top_card('onepiece'),
        }


def seed_initial_data():
    with sqlite3.connect(DB_PATH) as conn:
        if conn.execute('SELECT COUNT(*) FROM cards').fetchone()[0] > 0:
            return

    # Known high-value cards from June 2026 research
    cards = [
        ('ムンクピカチュウ',               'pokemon',  2500000, 'プロモ',   'プロモ'),
        ('リーリエ',                       'pokemon',  1280000, 'SR',       'サン&ムーン'),
        ('レックウザVMAX',                 'pokemon',  1050000, 'SA',       '蒼空ストリーム'),
        ('リザードンGX',                   'pokemon',   800000, 'HR',       '炎の咆哮'),
        ('マリィ',                         'pokemon',   300000, 'SAR',      '仰天のボルテッカー'),
        ('ピカチュウ',                     'pokemon',   250000, 'AR',       'スカーレット'),
        ('イーブイ',                       'pokemon',   150000, 'SAR',      'クレイバースト'),
        ('ミュウ',                         'pokemon',   120000, 'AR',       'フュージョンアーツ'),
        ('CSシャンクス',                   'onepiece', 4000000, 'CSプロモ', 'チャンピオンシップ'),
        ('シリアルニカ',                   'onepiece', 2000000, 'シリアル', '特別配布'),
        ('モンキー・D・ルフィ(金)SP',      'onepiece', 1780000, 'SP',       'OP-11 神速の拳'),
        ('モンキー・D・ルフィ SP',         'onepiece',  898000, 'SP',       'OP-01 新時代の主役'),
        ('CSサカズキ',                     'onepiece',  600000, 'CSプロモ', 'チャンピオンシップ'),
        ('ロロノア・ゾロ SP',              'onepiece',  400000, 'SP',       'OP-07'),
        ('ナミ コミパラ',                  'onepiece',  120000, 'コミパラ', 'OP-02'),
    ]

    with sqlite3.connect(DB_PATH) as conn:
        for name, game, price, rarity, set_name in cards:
            card_id = _upsert_card(conn, name, game, rarity, set_name)
            # Insert ~6 weeks of simulated history so charts look good immediately
            for weeks_ago in range(6, 0, -1):
                past_price = int(price * random.uniform(0.65, 0.95))
                past_date = (datetime.now() - timedelta(weeks=weeks_ago)).strftime('%Y-%m-%d %H:%M:%S')
                conn.execute(
                    'INSERT INTO prices (card_id, price, source, recorded_at) VALUES (?, ?, ?, ?)',
                    (card_id, past_price, 'seed', past_date)
                )
            conn.execute(
                'INSERT INTO prices (card_id, price, source) VALUES (?, ?, ?)',
                (card_id, price, 'seed')
            )
