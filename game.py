# game.py
import random
import json
import os

# ---------- ДАННЫЕ ВРАГОВ И БОССОВ ----------
ENEMIES = [
    {"name": "Скелет", "health": 50, "attack": 10, "defense": 5, "gold": 20},
    {"name": "Ведьма", "health": 70, "attack": 13, "defense": 8, "gold": 30},
    {"name": "Циклоп", "health": 80, "attack": 15, "defense": 10, "gold": 40},
    {"name": "Стражник", "health": 90, "attack": 17, "defense": 12, "gold": 60}
]

# --- Промежуточные боссы (этаж 10) ---
MID_BOSSES = [
    {"name": "Гидра", "health": 120, "attack": 18, "defense": 18, "gold": 150},
    {"name": "Дракон", "health": 130, "attack": 20, "defense": 16, "gold": 150},
    {"name": "Дьявол", "health": 110, "attack": 22, "defense": 20, "gold": 150}
]

# --- Финальный босс (этаж 25) ---
FINAL_BOSS = {"name": "Тёмный Принц", "health": 666, "attack": 30, "defense": 30, "gold": 666}

# ---------- ПУТИ СОХРАНЕНИЯ ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SAVE_DIR = os.path.join(BASE_DIR, "saves")

def ensure_save_dir():
    if not os.path.exists(SAVE_DIR):
        os.makedirs(SAVE_DIR)

# ---------- ФУНКЦИИ СОХРАНЕНИЯ (С ПОДДЕРЖКОЙ ДОСТИЖЕНИЙ И ПОБЕД) ----------
def save_game(user_id: int, player_data: dict, floor: int, wins: int,
                  kills_stats: dict, last_message_id: int = None, achievements: dict = None):
    data = {
        "player": player_data,
        "floor": floor,
        "wins": wins,
        "kills_stats": kills_stats,
        "last_message_id": last_message_id,
        "achievements": achievements if achievements is not None else {}
    }
    try:
        filename = os.path.join(SAVE_DIR, f"user_{user_id}.json")
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"Сохранение для {user_id} выполнено в {filename}")
    except Exception as e:
        print(f"Ошибка сохранения: {e}")

def load_game(user_id: int):
    filename = os.path.join(SAVE_DIR, f"user_{user_id}.json")
    if not os.path.exists(filename):
        return None
    try:
        with open(filename, "r", encoding="utf-8") as f:
            data = json.load(f)
        data['achievements'] = data.get('achievements', {})
        return data
    except Exception as e:
        print(f"Ошибка загрузки: {e}")
        return None

# ---------- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ИГРЫ ----------
def heal(player: dict) -> str:
    if player["health potions"] > 0:
        old_hp = player["health"]
        player["health"] = min(100, player["health"] + 30)
        player["health potions"] -= 1
        return f"🧪 Вы выпили зелье здоровья! HP: {old_hp} → {player['health']}. Осталось зелий: {player['health potions']}"
    else:
        return "❌ У вас нет зелий здоровья!"

def show_stats(player: dict) -> str:
    health_display = max(0, player["health"])
    stats = (
        f"=== 👤 Ваш герой {player['name']} ===\n"
        f"❤️ Здоровье: {health_display}/100\n"
        f"⚔️ Атака: {player['attack']}\n"
        f"🛡️ Защита: {player['defense']}\n"
        f"💰 Золото: {player['gold']}\n"
        f"🧪 Зелья: {player['health potions']}"
    )
    if player['inventory']:
        stats += f"\n🎒 Инвентарь: {', '.join(player['inventory'])}"
    return stats

def get_enemy_for_floor(floor: int) -> dict:
    base_enemy = random.choice(ENEMIES).copy()
    if floor > 8:
        multiplier = 1 + (floor - 1) * 0.03
        base_enemy["health"] = int(base_enemy["health"] * multiplier)
        base_enemy["attack"] = int(base_enemy["attack"] * (1 + (floor - 1) * 0.03))
        base_enemy["gold"] = int(base_enemy["gold"] * (multiplier / 2))
    return base_enemy

def get_random_boss() -> dict:
    return random.choice(MID_BOSSES).copy()

def get_mid_boss() -> dict:
    return random.choice(MID_BOSSES).copy()

def get_final_boss() -> dict:
    return FINAL_BOSS.copy()

# ---------- МАГАЗИН ----------
def buy_potion(player: dict) -> str:
    if player["gold"] >= 20:
        player["gold"] -= 20
        player["health potions"] += 1
        return "🧪 Вы купили зелье здоровья! -20 золота."
    else:
        return "❌ Недостаточно золота! Зелье стоит 20."

def buy_sword(player: dict) -> str:
    if player["gold"] >= 65:
        player["gold"] -= 65
        player["attack"] += 10
        player["inventory"].append("Меч (+10 атаки)")
        return "⚔️ Вы купили меч! Атака +10."
    else:
        return "❌ Недостаточно золота! Меч стоит 65."

def buy_shield(player: dict) -> str:
    if player["gold"] >= 50:
        player["gold"] -= 50
        player["defense"] += 10
        player["inventory"].append("Щит (+10 защиты)")
        return "🛡️ Вы купили щит! Защита +10."
    else:
        return "❌ Недостаточно золота! Щит стоит 50."

# ---------- БОЕВАЯ СИСТЕМА ----------
def apply_player_attack(player: dict, enemy: dict) -> tuple[int, int, str]:
    damage = max(1, player["attack"] - enemy["defense"] // 2)
    enemy["health"] -= damage
    msg = f"⚔️ Вы нанесли {damage} урона {enemy['name']}."
    return damage, enemy["health"], msg

def apply_enemy_attack(player: dict, enemy: dict) -> tuple[int, int, str]:
    reduction = player["defense"] // 2
    damage = max(1, enemy["attack"] - reduction)
    min_damage = max(1, int(enemy["attack"] * 0.4))
    damage = max(damage, min_damage)
    player["health"] -= damage
    msg = f"💥 {enemy['name']} нанёс вам {damage} урона!"
    return damage, player["health"], msg

def is_battle_over(player: dict, enemy: dict) -> tuple[bool, str]:
    if player["health"] <= 0:
        return True, "💀 Вы погибли в бою... Игра окончена."
    if enemy["health"] <= 0:
        reward = enemy["gold"]
        player["gold"] += reward
        return True, f"🎉 Победа! Вы получили {reward} золота."
    return False, ""

# ---------- СОБЫТИЯ НА ЭТАЖЕ ----------
def get_room_event(floor: int) -> dict:
    if floor == 9 or floor == 24:
        return {"type": "shop"}
    event_type = random.choices(
        ["enemy", "treasure", "empty", "shop", "fountain", "trap", "portal"],
        weights=[25, 18, 15, 15, 15, 7, 5]
    )[0]

    if event_type == "fountain":
        return {"type": "fountain", "heal": 30}
    elif event_type == "trap":
        damage = random.randint(10, 25)
        avoid_chance = 50
        return {"type": "trap", "damage": damage, "avoid_chance": avoid_chance}
    elif event_type == "portal":
        delta = random.randint(-5, 5)
        new_floor = floor + delta
        new_floor = max(1, min(25, new_floor))
        if floor < 10:
            new_floor = max(1, min(new_floor, 9))
        elif floor > 10:
            new_floor = max(11, min(new_floor, 24))
        elif floor == 10:
            new_floor = 9
        if new_floor == 10:
            new_floor = 9
        elif new_floor == 25:
            new_floor = 24
        return {"type": "portal", "new_floor": new_floor}
    elif event_type == "treasure":
        money = random.randint(15, 50)
        item_variant = random.choice(["gold", "sword", "shield"])
        if item_variant == "gold":
            return {"type": "treasure", "reward_type": "gold", "amount": money}
        elif item_variant == "sword":
            return {"type": "treasure", "reward_type": "sword", "item_name": "Меч(+10 атаки)", "attack_bonus": 10}
        else:
            return {"type": "treasure", "reward_type": "shield", "item_name": "Щит(+15 защиты)", "defense_bonus": 10}
    elif event_type == "enemy":
        return {"type": "enemy", "enemy": get_enemy_for_floor(floor)}
    elif event_type == "empty":
        return {"type": "empty"}
    else:  # shop
        return {"type": "shop"}

def apply_treasure(player: dict, treasure_data: dict) -> str:
    if treasure_data["reward_type"] == "gold":
        player["gold"] += treasure_data["amount"]
        return f"💰 Вы нашли {treasure_data['amount']} золота!"
    elif treasure_data["reward_type"] == "sword":
        player["attack"] += treasure_data["attack_bonus"]
        player["inventory"].append(treasure_data["item_name"])
        return f"⚔️ Вы нашли {treasure_data['item_name']}! Атака +{treasure_data['attack_bonus']}."
    elif treasure_data["reward_type"] == "shield":
        player["defense"] += treasure_data["defense_bonus"]
        player["inventory"].append(treasure_data["item_name"])
        return f"🛡️ Вы нашли {treasure_data['item_name']}! Защита +{treasure_data['defense_bonus']}."
    return ""

# ---------- ДОСТИЖЕНИЯ ----------
ACHIEVEMENTS = {
    "first_floor": {"name": "Новичок", "desc": "Пройдите 1 этаж", "type": "floor", "value": 1},
    "floor_10": {"name": "Исследователь", "desc": "Пройдите 10 этажей", "type": "floor", "value": 10},
    "floor_25": {"name": "Воин", "desc": "Дойдите до 25 этажа (финала)", "type": "floor", "value": 25},
    "gold_100": {"name": "Копейка рубль бережёт", "desc": "Накопите 100 золота", "type": "gold", "value": 100},
    "gold_500": {"name": "Богач", "desc": "Накопите 500 золота", "type": "gold", "value": 500},
    "gold_1000": {"name": "Миллионер", "desc": "Накопите 1000 золота", "type": "gold", "value": 1000},
    "kill_skeleton": {"name": "Костолом", "desc": "Убейте 10 скелетов", "type": "kill", "enemy": "Скелет", "value": 10},
    "kill_witch": {"name": "Ведьмак", "desc": "Убейте 10 ведьм", "type": "kill", "enemy": "Ведьма", "value": 10},
    "kill_cyclops": {"name": "Циклопоборец", "desc": "Убейте 10 циклопов", "type": "kill", "enemy": "Циклоп", "value": 10},
    "kill_guard": {"name": "Стражник", "desc": "Убейте 10 стражников", "type": "kill", "enemy": "Стражник", "value": 10},
    "total_kills": {"name": "Массовый убийца", "desc": "Убейте 10 врагов", "type": "total_kills", "value": 10},
    "item_sword": {"name": "Кузнец", "desc": "Купите меч", "type": "item", "item": "Меч(+10 атаки)"},
    "item_shield": {"name": "Твердыня", "desc": "Купите щит", "type": "item", "item": "Щит(+10 защиты)"},
    "first_boss": {"name": "Победитель босса", "desc": "Одолейте промежуточного босса на 10 этаже", "type": "mid_boss"},
    "final_boss": {"name": "Легенда", "desc": "Одолейте финального босса и завершите игру", "type": "final_boss"},
}

def init_achievements(context):
    if 'achievements' not in context.user_data:
        context.user_data['achievements'] = {}

def update_achievements_on_event(context, event_type, **kwargs):
    triggered = []
    achievements = context.user_data.get('achievements', {})
    if event_type == "kill":
        enemy_name = kwargs.get("enemy_name")
        current_kills = context.user_data.get('kills_stats', {}).get(enemy_name, 0)
        for ach_key, ach_data in ACHIEVEMENTS.items():
            if ach_data.get("type") == "kill" and ach_data.get("enemy") == enemy_name:
                if current_kills >= ach_data["value"] and ach_key not in achievements:
                    achievements[ach_key] = True
                    triggered.append(ACHIEVEMENTS[ach_key]["name"] + ": " + ACHIEVEMENTS[ach_key]["desc"])
        total_kills = sum(context.user_data.get('kills_stats', {}).values())
        if total_kills >= 10 and "total_kills" not in achievements:
            achievements["total_kills"] = True
            triggered.append(ACHIEVEMENTS["total_kills"]["name"] + ": " + ACHIEVEMENTS["total_kills"]["desc"])

    elif event_type == "gold":
        current_gold = kwargs.get("current_gold")
        for ach_key, ach_data in ACHIEVEMENTS.items():
            if ach_data.get("type") == "gold" and current_gold >= ach_data["value"]:
                if ach_key not in achievements:
                    achievements[ach_key] = True
                    triggered.append(ACHIEVEMENTS[ach_key]["name"] + ": " + ACHIEVEMENTS[ach_key]["desc"])

    elif event_type == "floor":
        current_floor = kwargs.get("floor")
        for ach_key, ach_data in ACHIEVEMENTS.items():
            if ach_data.get("type") == "floor" and current_floor >= ach_data["value"]:
                if ach_key not in achievements:
                    achievements[ach_key] = True
                    triggered.append(ACHIEVEMENTS[ach_key]["name"] + ": " + ACHIEVEMENTS[ach_key]["desc"])

    elif event_type == "item":
        item_name = kwargs.get("item_name")
        for ach_key, ach_data in ACHIEVEMENTS.items():
            if ach_data.get("type") == "item" and ach_data.get("item") == item_name:
                if ach_key not in achievements:
                    achievements[ach_key] = True
                    triggered.append(ACHIEVEMENTS[ach_key]["name"] + ": " + ACHIEVEMENTS[ach_key]["desc"])

    elif event_type == "mid_boss":
        if "first_boss" not in achievements:
            achievements["first_boss"] = True
            triggered.append(ACHIEVEMENTS["first_boss"]["name"] + ": " + ACHIEVEMENTS["first_boss"]["desc"])

    elif event_type == "final_boss":
        if "final_boss" not in achievements:
            achievements["final_boss"] = True
            triggered.append(ACHIEVEMENTS["final_boss"]["name"] + ": " + ACHIEVEMENTS["final_boss"]["desc"])

    context.user_data['achievements'] = achievements
    return triggered

def get_achievements_text(context):
    achievements = context.user_data.get('achievements', {})
    if not achievements:
        return "🏆 Пока нет достижений. Играйте активнее!"
    lines = ["🏆 **Ваши достижения:**"]
    for ach_key in achievements:
        if ach_key in ACHIEVEMENTS:
            lines.append(f"✅ {ACHIEVEMENTS[ach_key]['name']} – {ACHIEVEMENTS[ach_key]['desc']}")
    return "\n".join(lines)

# ---------- ТАБЛИЦА ЛИДЕРОВ (только победы, золото, убийства) ----------
LEADERBOARD_FILE = os.path.join(BASE_DIR, "leaderboard.json")

def update_leaderboard(user_id, name, gold, kills, wins=None):
    try:
        os.makedirs(os.path.dirname(LEADERBOARD_FILE), exist_ok=True)
        if os.path.exists(LEADERBOARD_FILE):
            with open(LEADERBOARD_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = {"wins": {}, "gold": {}, "kills": {}}
        uid = str(user_id)
        # По золоту (максимальное)
        if uid not in data["gold"] or gold > data["gold"][uid]["score"]:
            data["gold"][uid] = {"name": name, "score": gold}
        # По количеству убийств
        if uid not in data["kills"] or kills > data["kills"][uid]["score"]:
            data["kills"][uid] = {"name": name, "score": kills}
        # По количеству побед (суммируем)
        if wins is not None:
            if uid not in data["wins"]:
                data["wins"][uid] = {"name": name, "score": wins}
            else:
                if wins > data["wins"][uid]["score"]:
                    data["wins"][uid]["score"] = wins
        with open(LEADERBOARD_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Ошибка обновления лидерборда: {e}")

def get_leaderboard_text(category="wins", limit=10):
    if not os.path.exists(LEADERBOARD_FILE):
        return "📊 Таблица лидеров пока пуста."
    try:
        with open(LEADERBOARD_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return "Ошибка чтения таблицы лидеров."
    if category not in data or not data[category]:
        return f"В категории '{category}' пока нет участников."
    sorted_list = sorted(data[category].items(), key=lambda x: x[1]["score"], reverse=True)[:limit]
    lines = [f"🏅 **Топ {limit} по {category}:**"]
    for i, (uid, entry) in enumerate(sorted_list, 1):
        lines.append(f"{i}. {entry['name']} – {entry['score']}")
    return "\n".join(lines)

# ---------- СОЗДАНИЕ НОВОГО ИГРОКА ----------
def create_new_player(name: str) -> dict:
    return {
        "name": name,
        "health": 100,
        "attack": 15,
        "defense": 10,
        "gold": 0,
        "health potions": 2,
        "inventory": []
    }