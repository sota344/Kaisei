import requests
from bs4 import BeautifulSoup
import database as db
import logging
import time
import re

logger = logging.getLogger(__name__)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept-Language': 'ja-JP,ja;q=0.9,en;q=0.8',
    'Accept': 'text/html,application/xhtml+xml,application/xhtml+xml,*/*;q=0.8',
}


def _get(url, timeout=15):
    resp = requests.get(url, headers=HEADERS, timeout=timeout)
    resp.raise_for_status()
    resp.encoding = resp.apparent_encoding or 'utf-8'
    return resp.text


def _to_int(text):
    cleaned = re.sub(r'[^\d]', '', str(text))
    return int(cleaned) if cleaned else None


def _scrape_toreca_net(game):
    """toreca.net price-up rankings for pokemon or onepiece"""
    game_path = 'pokemon' if game == 'pokemon' else 'onepiece'
    url = f'https://toreca.net/{game_path}/price_up'
    source = 'toreca.net'

    try:
        html = _get(url)
        soup = BeautifulSoup(html, 'lxml')
        results = []

        # Try table rows first
        rows = soup.select('table tbody tr')
        for row in rows[:60]:
            cells = row.find_all('td')
            if len(cells) < 3:
                continue
            name = cells[1].get_text(strip=True) if len(cells) > 1 else ''
            price = _to_int(cells[2].get_text(strip=True)) if len(cells) > 2 else None
            rarity = cells[3].get_text(strip=True) if len(cells) > 3 else ''
            set_name = cells[4].get_text(strip=True) if len(cells) > 4 else ''
            if name and price and price > 0:
                db.add_card_price(name, game, price, rarity=rarity, set_name=set_name, source=source)
                results.append({'name': name, 'price': price})

        # Fallback: generic card list items
        if not results:
            for item in soup.select('.card-item, .ranking-item, .price-item, li[class*="card"]')[:60]:
                name_el = item.select_one('.name, .card-name, h3, h4, a')
                price_el = item.select_one('.price, [class*="price"], [class*="value"]')
                if name_el and price_el:
                    name = name_el.get_text(strip=True)
                    price = _to_int(price_el.get_text(strip=True))
                    if name and price:
                        db.add_card_price(name, game, price, source=source)
                        results.append({'name': name, 'price': price})

        logger.info(f'toreca.net {game}: {len(results)} cards')
        return results

    except Exception as e:
        logger.error(f'toreca.net {game} failed: {e}')
        return []


def _scrape_atari_site(game):
    """pokeka-atari.jp or onepiece-card-atari.jp top-100 ranking"""
    if game == 'pokemon':
        url = 'https://pokeka-atari.jp/ranking/top100'
        source = 'pokeka-atari.jp'
    else:
        url = 'https://onepiece-card-atari.jp/ranking/soaring'
        source = 'onepiece-card-atari.jp'

    try:
        html = _get(url)
        soup = BeautifulSoup(html, 'lxml')
        results = []

        for row in soup.select('table tbody tr')[:60]:
            cells = row.find_all('td')
            if len(cells) < 2:
                continue
            name = cells[1].get_text(strip=True) if len(cells) > 1 else ''
            price = _to_int(cells[2].get_text(strip=True)) if len(cells) > 2 else None
            if name and price and price > 0:
                db.add_card_price(name, game, price, source=source)
                results.append({'name': name, 'price': price})

        logger.info(f'{source}: {len(results)} cards')
        return results

    except Exception as e:
        logger.error(f'{source} failed: {e}')
        return []


def scrape_all():
    results = {}
    for game in ['pokemon', 'onepiece']:
        r1 = _scrape_toreca_net(game)
        time.sleep(2)
        r2 = _scrape_atari_site(game)
        time.sleep(2)
        results[game] = len(r1) + len(r2)
    logger.info(f'Scrape complete: {results}')
    return results
