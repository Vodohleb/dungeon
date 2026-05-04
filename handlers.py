from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes, ConversationHandler, CallbackQueryHandler,
    CommandHandler, MessageHandler, filters
)

import asyncio
import os
import random
from game import (
    create_new_player, show_stats, heal, get_enemy_for_floor,
    get_mid_boss, get_final_boss,
    buy_potion, buy_sword, buy_shield,
    apply_player_attack, apply_enemy_attack, get_room_event, apply_treasure,
    save_game, load_game, SAVE_DIR,
    update_achievements_on_event, get_achievements_text,
    update_leaderboard, get_leaderboard_text
)

async def delete_after(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_id: int, delay: int = 15):
    await asyncio.sleep(delay)
    try:
        await context.bot.delete_message(chat_id=chat_id, message_id=message_id)
    except Exception:
        pass


# Состояния
WAITING_FOR_NAME, MAIN_MENU, DUNGEON_FLOOR, IN_BATTLE, IN_SHOP, SHOW_STATS, GAME_OVER, SHOP_EXIT_MENU = range(8)


# ---------- Вспомогательные функции ----------
def get_user_id(update: Update) -> int:
    return update.effective_user.id

def get_player(context):
    if 'player' not in context.user_data:
        context.user_data['player'] = create_new_player("")
    return context.user_data['player']

def get_current_enemy(context):
    return context.user_data.get('current_enemy')

def set_current_enemy(context, enemy):
    context.user_data['current_enemy'] = enemy

def get_current_floor(context):
    return context.user_data.get('current_floor', 1)

def set_current_floor(context, floor):
    context.user_data['current_floor'] = floor

def init_kills_stats(context):
    if 'kills_stats' not in context.user_data:
        context.user_data['kills_stats'] = {}

def add_kill(context, enemy_name):
    stats = context.user_data.get('kills_stats', {})
    stats[enemy_name] = stats.get(enemy_name, 0) + 1
    context.user_data['kills_stats'] = stats

def get_kills_stats_text(context):
    stats = context.user_data.get('kills_stats', {})
    if not stats:
        return "🤺 Вы не убили ни одного врага."
    lines = ["🤺 **Убито врагов:**"]
    for name, count in stats.items():
        lines.append(f"   {name} – {count}")
    return "\n".join(lines)

def total_kills(context) -> int:
    return sum(context.user_data.get('kills_stats', {}).values())

def has_save(user_id: int) -> bool:
    """Проверяет, существует ли файл сохранения для данного пользователя."""
    save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
    return os.path.exists(save_path)

# ---------- Обработчики ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "🏰 Добро пожаловать в **Подземелье**!\n\n"
        "Как нам тебя называть? (Введи своё имя)"
    )
    return WAITING_FOR_NAME

async def receive_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    name = update.message.text.strip()
    if not name:
        await update.message.reply_text("Имя не может быть пустым. Попробуй ещё раз:")
        return WAITING_FOR_NAME

    player = get_player(context)
    player["name"] = name
    context.user_data['user_id'] = get_user_id(update)

    # Формируем клавиатуру в зависимости от наличия сохранения
    keyboard = []
    user_id = get_user_id(update)
    if has_save(user_id):
        keyboard.append([InlineKeyboardButton("▶️ Продолжить игру", callback_data='continue_game')])
    keyboard.append([InlineKeyboardButton("🆕 Новая игра", callback_data='new_game')])
    keyboard.append([InlineKeyboardButton("📊 Моя статистика", callback_data='show_stats')])
    keyboard.append([InlineKeyboardButton("🏆 Таблица лидеров", callback_data='leaderboard')])
    keyboard.append([InlineKeyboardButton("🚪 Выйти из игры", callback_data='exit_game')])

    await update.message.reply_text(
        f"Рад познакомиться, {name}! Что желаешь сделать?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return MAIN_MENU

async def main_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    data = query.data
    chat_id = query.message.chat_id

    if data == 'continue_game':
        last_msg_id = context.user_data.pop('last_message_id', None)
        if last_msg_id:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=last_msg_id)
            except Exception:
                pass
        user_id = get_user_id(update)
        saved = load_game(user_id)
        if saved:
            context.user_data['player'] = saved['player']
            set_current_floor(context, saved['floor'])  # <-- добавить
            context.user_data['kills_stats'] = saved.get('kills_stats', {})
            context.user_data['last_message_id'] = saved.get('last_message_id')
            context.user_data['achievements'] = saved.get('achievements', {})
            context.user_data['wins'] = saved.get('wins', 0)  # оставить одну
        else:
            old_name = get_player(context).get("name", "")
            context.user_data['player'] = create_new_player(old_name)
            set_current_floor(context, 1)
            context.user_data['kills_stats'] = {}
            context.user_data.pop('current_enemy', None)
            context.user_data['achievements'] = {}
        context.user_data.pop('current_enemy', None)
        return await enter_dungeon(update, context)

    elif data == 'new_game':
        # Сброс данных и удаление сохранения
        user_id = get_user_id(update)
        save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
        if os.path.exists(save_path):
            os.remove(save_path)
        # Очищаем данные в памяти (но оставляем user_id и, возможно, имя для истории)
        context.user_data['player'] = create_new_player("")  # пустое имя
        set_current_floor(context, 1)
        context.user_data['kills_stats'] = {}
        context.user_data.pop('current_enemy', None)
        context.user_data['achievements'] = {}
        context.user_data['wins'] = 0
        # Удаляем старое сообщение с меню (опционально)
        last_msg_id = context.user_data.pop('last_message_id', None)
        if last_msg_id:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=last_msg_id)
            except Exception:
                pass
        # Переходим в состояние запроса имени
        await query.message.reply_text(
            "🏰 Добро пожаловать в **Подземелье**!\n\nКак нам тебя называть? (Введи своё имя)")
        return WAITING_FOR_NAME

    elif data == 'show_stats':
        player = get_player(context)
        stats_text = show_stats(player)
        achievements_text = get_achievements_text(context)
        full_text = f"{stats_text}\n\n{achievements_text}"
        keyboard = [[InlineKeyboardButton("❌ Закрыть", callback_data='close_stats')]]
        msg = await query.message.reply_text(full_text, reply_markup=InlineKeyboardMarkup(keyboard))
        asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))
        return SHOW_STATS

    elif data == 'leaderboard':
        keyboard = [
            [InlineKeyboardButton("🏆 Победители", callback_data='top_wins')],
            [InlineKeyboardButton("💰 По золоту", callback_data='top_gold')],
            [InlineKeyboardButton("⚔️ По убийствам", callback_data='top_kills')]
        ]
        await query.message.reply_text("Выберите категорию:", reply_markup=InlineKeyboardMarkup(keyboard))
        return MAIN_MENU

    elif data == 'exit_game':
        last_msg_id = context.user_data.pop('last_message_id', None)
        if last_msg_id:
            try:
                await context.bot.delete_message(chat_id=chat_id, message_id=last_msg_id)
            except Exception:
                pass
        await query.edit_message_text("👋 До свидания! Возвращайся, если захочешь снова рискнуть.")
        return ConversationHandler.END

    return MAIN_MENU


async def enter_dungeon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    floor = get_current_floor(context)
    query = update.callback_query
    await query.message.delete()
    msg = await query.message.reply_text(f"👣 Вы спускаетесь на **{floor}** этаж подземелья.")
    context.user_data['last_message_id'] = msg.message_id
    return await explore_room(update, context)

async def explore_room(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    floor = get_current_floor(context)
    event = get_room_event(floor)
    event_type = event["type"]

    msg_id = context.user_data.get('last_message_id')
    if not msg_id:
        msg = await update.callback_query.message.reply_text("...")
        context.user_data['last_message_id'] = msg.message_id
        msg_id = msg.message_id
    chat_id = update.effective_chat.id

    if event_type == "enemy":
        enemy = event["enemy"]
        set_current_enemy(context, enemy)
        player = get_player(context)
        text = (
            f"📍 **Этаж {floor}**\n\n"
            f"⚔️ **Враг: {enemy['name']}**\n"
            f"❤️ Здоровье врага: {enemy['health']}\n\n"
            f"❤️ Ваше HP: {player['health']}"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
            [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
            [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
        ])
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=keyboard)
        return IN_BATTLE

    elif event_type == "treasure":
        player = get_player(context)
        message = apply_treasure(player, event)
        text = f"📍 **Этаж {floor}**\n\n🏺 Вы попали в сокровищницу\n\n🎁 Вы нашли сундук!\n{message}"
        keyboard = [[InlineKeyboardButton("⬇️ Следующий этаж", callback_data='next_floor')]]
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=InlineKeyboardMarkup(keyboard))
        # Проверка достижений: золото, предметы
        if "gold" in message:
            new_achs = update_achievements_on_event(context, 'gold', current_gold=player['gold'])
            for ach_msg in new_achs:
                msg = await context.bot.send_message(chat_id, f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, chat_id, msg.message_id, 15))
        if "Меч" in message or "Щит" in message:
            new_achs = update_achievements_on_event(context, 'item', item_name=("Меч" if "Меч" in message else "Щит"))
            for ach_msg in new_achs:
                msg = await context.bot.send_message(chat_id, f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, chat_id, msg.message_id, 15))
        save_game(get_user_id(update), player, floor, context.user_data.get('wins', 0),
                  context.user_data.get('kills_stats', {}),
                  context.user_data.get('last_message_id'),
                  context.user_data.get('achievements', {}))
        return DUNGEON_FLOOR

    elif event_type == "empty":
        text = f"📍 **Этаж {floor}**\n🍃 Комната пуста... Ничего интересного."
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📊 Моя статистика", callback_data='empty_stats')],
            [InlineKeyboardButton("⬇️ Следующий этаж", callback_data='next_floor')],
            [InlineKeyboardButton("❌ Завершить игру", callback_data='empty_game_exit')]
        ])
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=keyboard)
        return DUNGEON_FLOOR

    elif event_type == "shop":
        return await open_shop(update, context)

    # После elif event_type == "shop":
    elif event_type == "fountain":
        player = get_player(context)
        old_hp = player["health"]
        player["health"] = min(100, player["health"] + 30)
        text = f"📍 **Этаж {floor}**\n💧 Вы нашли Фонтан здоровья! HP: {old_hp} → {player['health']}."
        keyboard = [[InlineKeyboardButton("⬇️ Следующий этаж", callback_data='next_floor')]]
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id,
                                            reply_markup=InlineKeyboardMarkup(keyboard))
        return DUNGEON_FLOOR

    elif event_type == "trap":
        player = get_player(context)
        damage = event.get("damage", 15)  # из game.py: 10-25
        avoid_chance = event.get("avoid_chance", 50)  # из game.py: 50
        if random.randint(1, 100) <= avoid_chance:
            text = f"📍 **Этаж {floor}**\n⚡ Вы заметили ловушку и избежали её!"
            keyboard = [[InlineKeyboardButton("⬇️ Следующий этаж", callback_data='next_floor')]]
            await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id,
                                                reply_markup=InlineKeyboardMarkup(keyboard))
            return DUNGEON_FLOOR
        else:
            player["health"] -= damage
            text = f"📍 **Этаж {floor}**\n⚠️ Вы попали в ловушку и потеряли {damage} HP!"
            if player["health"] <= 0:
                # Игрок погиб – удаляем сохранение, показываем статистику и кнопку в меню
                user_id = get_user_id(update)
                save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
                if os.path.exists(save_path):
                    os.remove(save_path)
                stats_text = get_kills_stats_text(context)
                player_stats = show_stats(player)
                keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
                await context.bot.edit_message_text(
                    f"{text}\n\n💀 Вы погибли в ловушке. Игра окончена.\n\n{stats_text}\n\n{player_stats}",
                    chat_id=chat_id, message_id=msg_id, reply_markup=InlineKeyboardMarkup(keyboard)
                )
                return GAME_OVER
            else:
                # Игрок выжил – показываем сообщение и кнопку для перехода на следующий этаж
                keyboard = [[InlineKeyboardButton("⬇️ Следующий этаж", callback_data='next_floor')]]
                await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id,
                                                    reply_markup=InlineKeyboardMarkup(keyboard))
                return DUNGEON_FLOOR

    elif event_type == "portal":
        new_floor = event.get("new_floor", floor)
        set_current_floor(context, new_floor)
        text = f"📍 **Этаж {floor}**\n🌀 Вы попали в портал и переместились на этаж {new_floor}!"
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id)
        await asyncio.sleep(4)  # даём 3 секунды на прочтение
        return await explore_room(update, context)

# ---------- Переход на следующий этаж или босс ----------
async def next_floor(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    floor = get_current_floor(context)
    next_floor_num = floor + 1
    set_current_floor(context, next_floor_num)

    # Проверка достижений за этажи
    new_achs = update_achievements_on_event(context, 'floor', floor=next_floor_num)
    if new_achs:
        chat_id = update.effective_chat.id
        for ach_msg in new_achs:
            msg = await context.bot.send_message(chat_id, f"🏆 {ach_msg}")
            asyncio.create_task(delete_after(context, chat_id, msg.message_id, 15))

    if next_floor_num == 10:
        return await mid_boss_battle(update, context)
    elif next_floor_num == 25:
        return await final_boss_battle(update, context)
    else:
        chat_id = update.effective_chat.id
        msg_id = context.user_data.get('last_message_id')
        await context.bot.edit_message_text(
            f"⬇️ Вы поднимаетесь на **{next_floor_num}** этаж.",
            chat_id=chat_id, message_id=msg_id
        )
        player = get_player(context)
        save_game(get_user_id(update), player, next_floor_num, context.user_data.get('wins', 0),
                  context.user_data.get('kills_stats', {}),
                  context.user_data.get('last_message_id'),
                  context.user_data.get('achievements', {}))
        return await explore_room(update, context)

# ---------- Боевые функции ----------
async def start_battle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    player = get_player(context)
    enemy = get_current_enemy(context)
    floor = get_current_floor(context)

    text = f"📍 **Этаж {floor}**\n\n⚔️ **Враг: {enemy['name']}**\n❤️ Здоровье врага: {enemy['health']}\n\n❤️ Ваше HP: {player['health']}"
    keyboard = [
        [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
        [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
        [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
    ]
    msg_id = context.user_data.get('last_message_id')
    chat_id = update.effective_chat.id
    await context.bot.edit_message_text(
        text, chat_id=chat_id, message_id=msg_id,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return IN_BATTLE

async def battle_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    player = get_player(context)
    enemy = get_current_enemy(context)
    action = query.data

    if action == 'battle_attack':
        _, _, attack_msg = apply_player_attack(player, enemy)
        if enemy["health"] <= 0:
            player["gold"] += enemy["gold"]
            victory_msg = f"{attack_msg}\n\n🎉 Победа! Вы получили {enemy['gold']} золота."
            add_kill(context, enemy['name'])
            floor = get_current_floor(context)

            # Достижения: убийство
            trigger_kill = update_achievements_on_event(context, 'kill', enemy_name=enemy['name'])
            for ach_msg in trigger_kill:
                msg = await query.message.reply_text(f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

            # Достижения: золото
            trigger_gold = update_achievements_on_event(context, 'gold', current_gold=player['gold'])
            for ach_msg in trigger_gold:
                msg = await query.message.reply_text(f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

            # Промежуточный босс (этаж 10)
            if floor == 10 and enemy['name'] != get_final_boss()['name']:
                new_achs = update_achievements_on_event(context, 'mid_boss')
                for ach_msg in new_achs:
                    msg = await query.message.reply_text(f"🏆 {ach_msg}")
                    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

                # Устанавливаем этаж на 11 (после босса)
                set_current_floor(context, 11)
                # Сохраняем прогресс (этаж 11, текущий инвентарь, золото и т.д.)
                save_game(get_user_id(update), player, 11, context.user_data.get('wins', 0),
                          context.user_data.get('kills_stats', {}),
                          context.user_data.get('last_message_id'),
                          context.user_data.get('achievements', {}))
                keyboard = [
                    [InlineKeyboardButton("▶️ Продолжить игру", callback_data='continue_after_mid_boss')],
                    [InlineKeyboardButton("🏠 Выйти в меню", callback_data='to_menu')]
                ]
                await query.edit_message_text(
                    f"{victory_msg}\n\nВы победили босса! Желаете продолжить спуск?",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
                return GAME_OVER

            # Финальный босс
            if enemy['name'] == get_final_boss()['name']:
                new_achs = update_achievements_on_event(context, 'final_boss')
                stats_text = get_kills_stats_text(context)
                player_stats = show_stats(player)
                ach_text = get_achievements_text(context)
                await query.edit_message_text(
                    f"{victory_msg}\n\n{stats_text}\n\n{player_stats}\n\n{ach_text}\n\n"
                    f"🏆 **ВЫ ПРОШЛИ ИГРУ! ПОЗДРАВЛЯЕМ!** 🏆\n"
                    f"Игра завершена. Напишите /start, чтобы начать новое приключение.",
                    reply_markup=None
                )
                # Обновляем лидерборд
                # Получаем текущее количество побед из context.user_data (или из leaderboard)
                wins = context.user_data.get('wins', 0) + 1
                context.user_data['wins'] = wins
                update_leaderboard(get_user_id(update), player['name'], player['gold'], total_kills(context),wins)
                user_id = get_user_id(update)
                save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
                if os.path.exists(save_path):
                    os.remove(save_path)
                return ConversationHandler.END

            # Обычный враг или босс (после выбора continue)
            floor = get_current_floor(context)
            save_game(get_user_id(update), player, floor, context.user_data.get('wins', 0),
                      context.user_data.get('kills_stats', {}),
                      context.user_data.get('last_message_id'),
                      context.user_data.get('achievements', {}))
            return await next_floor(update, context)
        else:
            _, _, enemy_msg = apply_enemy_attack(player, enemy)
            if player["health"] <= 0:
                user_id = get_user_id(update)
                save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
                if os.path.exists(save_path):
                    os.remove(save_path)
                stats_text = get_kills_stats_text(context)
                player_stats = show_stats(player)
                keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
                await query.edit_message_text(
                    f"{attack_msg}\n{enemy_msg}\n💀 Вы погибли. Игра окончена.\n\n{stats_text}\n\n{player_stats}",
                    reply_markup=InlineKeyboardMarkup(keyboard)
                )
                return GAME_OVER
            floor = get_current_floor(context)
            text = f"📍 **Этаж {floor}**\n\n⚔️ **Враг: {enemy['name']}**\n❤️ Здоровье врага: {enemy['health']}\n\n❤️ Ваше HP: {player['health']}\n\n{attack_msg}\n{enemy_msg}"
            keyboard = [
                [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
                [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
                [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
            ]
            await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
            return IN_BATTLE

    elif action == 'battle_heal':
        heal_msg = heal(player)
        if player["health"] <= 0:
            user_id = get_user_id(update)
            save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
            if os.path.exists(save_path):
                os.remove(save_path)
            stats_text = get_kills_stats_text(context)
            player_stats = show_stats(player)
            keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
            await query.edit_message_text(f"{heal_msg}\n💀 Вы погибли. Игра окончена.\n\n{stats_text}\n\n{player_stats}", reply_markup=InlineKeyboardMarkup(keyboard))
            return GAME_OVER
        floor = get_current_floor(context)
        text = f"📍 **Этаж {floor}**\n\n⚔️ **Враг: {enemy['name']}**\n❤️ Здоровье врага: {enemy['health']}\n\n❤️ Ваше HP: {player['health']}\n\n{heal_msg}"
        keyboard = [
            [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
            [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
            [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
        ]
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
        return IN_BATTLE

    elif action == 'battle_exit':
        user_id = get_user_id(update)
        save_path = os.path.join(SAVE_DIR, f"user_{user_id}.json")
        if os.path.exists(save_path):
            os.remove(save_path)
        keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
        await query.edit_message_text("Вы сдались и покинули подземелье. Игра завершена.",
                                      reply_markup=InlineKeyboardMarkup(keyboard))
        context.user_data.pop('current_enemy', None)
        return GAME_OVER

    return IN_BATTLE

# ---------- МАГАЗИН ----------
async def open_shop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    player = get_player(context)
    floor = get_current_floor(context)
    text = f"📍 **Этаж {floor}**\n🏪 **Магазин**\n💰 У вас {player['gold']} золота.\n\nЧто желаете купить?"
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🧪 Зелье здоровья (20 золота)", callback_data='shop_potion')],
        [InlineKeyboardButton("⚔️ Меч +10 атаки (65 золота)", callback_data='shop_sword')],
        [InlineKeyboardButton("🛡️ Щит +10 защиты (50 золота)", callback_data='shop_shield')],
        [InlineKeyboardButton("🚪 Выйти из магазина", callback_data='shop_exit_menu')]
    ])
    chat_id = update.callback_query.message.chat_id
    msg_id = context.user_data.get('last_message_id')
    if msg_id:
        await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=keyboard)
    else:
        msg = await update.callback_query.message.reply_text(text, reply_markup=keyboard)
        context.user_data['last_message_id'] = msg.message_id
    return IN_SHOP

async def shop_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    player = get_player(context)
    action = query.data
    chat_id = query.message.chat_id
    msg_id = context.user_data.get('last_message_id')
    floor = get_current_floor(context)

    if action == 'shop_potion':
        result = buy_potion(player)

    elif action == 'shop_sword':
        result = buy_sword(player)
        if "Недостаточно" not in result:  # значит, покупка успешна
            new_achs = update_achievements_on_event(context, 'item', item_name="Меч(+10 атаки)")
            for ach_msg in new_achs:
                msg = await query.message.reply_text(f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

    elif action == 'shop_shield':
        result = buy_shield(player)
        if "Недостаточно" not in result:
            new_achs = update_achievements_on_event(context, 'item', item_name="Щит(+10 защиты)")
            for ach_msg in new_achs:
                msg = await query.message.reply_text(f"🏆 {ach_msg}")
                asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

    elif action == 'shop_exit_menu':
        return await shop_exit_menu(update, context)

    else:
        return IN_SHOP

    # Если была покупка, обновляем сообщение
    text = (
        f"📍 **Этаж {floor}**\n"
        f"🏪 **Магазин**\n"
        f"{result}\n\n"
        f"💰 У вас осталось {player['gold']} золота.\n\n"
        f"Что ещё желаете?"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🧪 Зелье здоровья (20 золота)", callback_data='shop_potion')],
        [InlineKeyboardButton("⚔️ Меч +10 атаки (65 золота)", callback_data='shop_sword')],
        [InlineKeyboardButton("🛡️ Щит +10 защиты (50 золота)", callback_data='shop_shield')],
        [InlineKeyboardButton("🚪 Выйти из магазина", callback_data='shop_exit_menu')]
    ])
    await context.bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=keyboard)
    save_game(get_user_id(update), player, floor, context.user_data.get('wins', 0),
              context.user_data.get('kills_stats', {}),
              context.user_data.get('last_message_id'),
              context.user_data.get('achievements', {}))
    return IN_SHOP

async def shop_exit_menu(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Показывает меню выбора после нажатия 'Выйти из магазина'."""
    query = update.callback_query
    await query.answer()
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Моя статистика", callback_data='exit_stats')],
        [InlineKeyboardButton("⬇️ Следующий этаж", callback_data='exit_next_floor')],
        [InlineKeyboardButton("❌ Завершить игру", callback_data='exit_game_over')]
    ])
    await query.edit_message_text("Выберите действие:", reply_markup=keyboard)
    return SHOP_EXIT_MENU

async def exit_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    player = get_player(context)
    stats_text = show_stats(player)
    achievements_text = get_achievements_text(context)
    keyboard = [[InlineKeyboardButton("❌ Закрыть", callback_data='close_exit_menu_stats')]]
    msg = await query.message.reply_text(f"{stats_text}\n\n{achievements_text}", reply_markup=InlineKeyboardMarkup(keyboard))
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))
    return SHOP_EXIT_MENU

async def close_exit_menu_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.delete()
    return SHOP_EXIT_MENU

async def exit_next_floor_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    msg_id = context.user_data.get('last_message_id')
    await context.bot.edit_message_text("🚪 Вы покинули магазин.", chat_id=chat_id, message_id=msg_id)
    return await next_floor(update, context)

async def exit_game_over_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    # Удаляем старое сообщение магазина
    last_msg_id = context.user_data.pop('last_message_id', None)
    if last_msg_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=last_msg_id)
        except Exception:
            pass
    # Отправляем новое сообщение с кнопкой
    keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
    await context.bot.send_message(chat_id=chat_id, text="❌ Вы завершили игру из магазина. До встречи!", reply_markup=InlineKeyboardMarkup(keyboard))
    context.user_data.pop('current_enemy', None)
    return GAME_OVER

# ---------- Промежуточный босс (этаж 10) ----------
async def mid_boss_battle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    boss = get_mid_boss()
    set_current_enemy(context, boss)
    player = get_player(context)
    text = f"🔥 **БОСС: {boss['name']}** 🔥\n❤️ Здоровье: {boss['health']}\n⚔️ Атака: {boss['attack']}\n🛡️ Защита: {boss['defense']}\n\n❤️ Ваше HP: {player['health']}\n\nЭто битва с сильным врагом!"
    keyboard = [
        [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
        [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
        [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
    ]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return IN_BATTLE

# ---------- Финальный босс (этаж 25) ----------
async def final_boss_battle(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    boss = get_final_boss()
    set_current_enemy(context, boss)
    player = get_player(context)
    text = (
        f"🔥 **ФИНАЛЬНЫЙ БОСС: {boss['name']}** 🔥\n"
        f"❤️ Здоровье: {boss['health']}\n"
        f"⚔️ Атака: {boss['attack']}\n"
        f"🛡️ Защита: {boss['defense']}\n\n"
        f"❤️ Ваше HP: {player['health']}\n\n"
        f"Это последняя битва!"
    )
    keyboard = [
        [InlineKeyboardButton("⚔️ Атаковать", callback_data='battle_attack')],
        [InlineKeyboardButton("🧪 Зелье здоровья", callback_data='battle_heal')],
        [InlineKeyboardButton("🚪 Сдаться и выйти", callback_data='battle_exit')]
    ]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return IN_BATTLE

# ---------- Выход из подземелья ----------
async def exit_game_from_dungeon(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    last_msg_id = context.user_data.pop('last_message_id', None)
    if last_msg_id:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=last_msg_id)
        except Exception:
            pass
    keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
    await context.bot.send_message(chat_id=chat_id, text="Вы покинули подземелье. Игра завершена.", reply_markup=InlineKeyboardMarkup(keyboard))
    context.user_data.pop('current_enemy', None)
    return GAME_OVER

async def back_to_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    user_id = get_user_id(update)
    keyboard = []
    if has_save(user_id):
        keyboard.append([InlineKeyboardButton("▶️ Продолжить игру", callback_data='continue_game')])
    keyboard.append([InlineKeyboardButton("🆕 Новая игра", callback_data='new_game')])
    keyboard.append([InlineKeyboardButton("📊 Моя статистика", callback_data='show_stats')])
    keyboard.append([InlineKeyboardButton("🏆 Таблица лидеров", callback_data='leaderboard')])
    keyboard.append([InlineKeyboardButton("🚪 Выйти из игры", callback_data='exit_game')])
    await query.edit_message_text("Главное меню. Что дальше?", reply_markup=InlineKeyboardMarkup(keyboard))
    return MAIN_MENU

async def start_over(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = get_user_id(update)
    saved = load_game(user_id)
    if saved:
        context.user_data['player'] = saved['player']
        set_current_floor(context, saved['floor'])
        context.user_data['kills_stats'] = saved.get('kills_stats', {})
        context.user_data['last_message_id'] = saved.get('last_message_id')
        context.user_data['achievements'] = saved.get('achievements', {})
        context.user_data['wins'] = saved.get('wins', 0)
        # Клавиатура с кнопкой "Продолжить"
        keyboard = [
            [InlineKeyboardButton("▶️ Продолжить игру", callback_data='continue_game')],
            [InlineKeyboardButton("🆕 Новая игра", callback_data='new_game')],
            [InlineKeyboardButton("📊 Моя статистика", callback_data='show_stats')],
            [InlineKeyboardButton("🏆 Таблица лидеров", callback_data='leaderboard')],
            [InlineKeyboardButton("🚪 Выйти из игры", callback_data='exit_game')]
        ]
    else:
        # Клавиатура без кнопки "Продолжить"
        keyboard = [
            [InlineKeyboardButton("🆕 Новая игра", callback_data='new_game')],
            [InlineKeyboardButton("📊 Моя статистика", callback_data='show_stats')],
            [InlineKeyboardButton("🏆 Таблица лидеров", callback_data='leaderboard')],
            [InlineKeyboardButton("🚪 Выйти из игры", callback_data='exit_game')]
        ]
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("Добро пожаловать обратно! Что желаешь сделать?", reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.message.reply_text("Выберите действие:", reply_markup=InlineKeyboardMarkup(keyboard))
    return MAIN_MENU

async def game_over_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    await query.message.delete()
    user_id = get_user_id(update)
    keyboard = []
    if has_save(user_id):
        keyboard.append([InlineKeyboardButton("▶️ Продолжить игру", callback_data='continue_game')])
    keyboard.append([InlineKeyboardButton("🆕 Новая игра", callback_data='new_game')])
    keyboard.append([InlineKeyboardButton("📊 Моя статистика", callback_data='show_stats')])
    keyboard.append([InlineKeyboardButton("🏆 Таблица лидеров", callback_data='leaderboard')])
    keyboard.append([InlineKeyboardButton("🚪 Выйти из игры", callback_data='exit_game')])
    await context.bot.send_message(chat_id=chat_id, text="Главное меню. Что дальше?", reply_markup=InlineKeyboardMarkup(keyboard))
    return MAIN_MENU

async def continue_after_mid_boss_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    # Этаж уже установлен на 11, просто переходим к исследованию комнаты
    return await explore_room(update, context)

# ---------- Команды ----------
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = (
        "📖 **Помощь по игре «Подземелье»**\n\n"
        "🎮 **Управление:**\n"
        "   • Используй кнопки под сообщениями.\n"
        "   • Команды: /start, /help, /inventory, /stats, /top\n\n"
        "⚔️ **Бой:**\n"
        "   • Атакуй и используй зелья, нажимая кнопки.\n"
        "   • После победы над врагом переходишь к следующему этажу.\n"
        "   • Враг атакует после каждого твоего хода (кроме лечения).\n\n"
        "🏪 **Магазин:**\n"
        "   • Можно купить зелья, оружие и броню.\n"
        "   • После выхода из магазина выбирай: статистика, следующий этаж или выход.\n\n"
        "🎲 События на этажах:\n"
        "    • Фонтан здоровья – восстановление 30 HP.\n"
        "    • Ловушка – потеря 10–25 HP (шанс избежать 50%).\n"
        "    • Портал – телепорт на ±5 этажей (кроме 10 и 25).\n"
        "    • Сокровищница – золото, меч или щит.\n"
        "    • Пустая комната – ничего не происходит.\n\n"
        "🏆 **Цель:**\n"
        "   • Пройти 25 этажей и победить финального босса.\n"
        "   • На 10 этаже встретится сильный босс.\n"
        "   • Убивай врагов, собирай сокровища и улучшай героя.\n\n"
        "🔄 **Сохранение:**\n"
        "   • Прогресс сохраняется автоматически.\n"
        "   • Используй кнопки «Продолжить игру» и «Новая игра» в главном меню.\n\n"
        "🏅 **Достижения и лидерборд:**\n"
        "   • За особые успехи ты получаешь достижения и награду.\n"
        "   • Команда /top – топ игроков (туда можно попасть после прохождения игры)).\n\n"
        "❓ Если возникли вопросы – пиши разработчику. @Vodohleb07"
    )
    msg = await update.message.reply_text(help_text, parse_mode='Markdown')
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 30))

async def inventory_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    player = get_player(context)
    if player.get('inventory') and len(player['inventory']) > 0:
        items = "\n".join(f"• {item}" for item in player['inventory'])
        await update.message.reply_text(f"🎒 **Ваш инвентарь:**\n{items}", parse_mode='Markdown')
    else:
        await update.message.reply_text("🎒 Ваш инвентарь пуст.", parse_mode='Markdown')

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    player = get_player(context)
    stats_text = show_stats(player)
    achievements_text = get_achievements_text(context)
    await update.message.reply_text(f"{stats_text}\n\n{achievements_text}", parse_mode='Markdown')


async def top_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🏆 Победители", callback_data='top_wins')],
        [InlineKeyboardButton("💰 По золоту", callback_data='top_gold')],
        [InlineKeyboardButton("⚔️ По убийствам", callback_data='top_kills')]
    ]
    msg = await update.message.reply_text("Выберите категорию для таблицы лидеров:",
                                          reply_markup=InlineKeyboardMarkup(keyboard))
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))


async def top_gold_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = get_leaderboard_text("gold", 10)
    msg = await query.edit_message_text(text, parse_mode='Markdown')
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))

async def top_kills_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = get_leaderboard_text("kills", 10)
    msg = await query.edit_message_text(text, parse_mode='Markdown')
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))



# ---------- Обработчики для пустой комнаты ----------
async def empty_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    player = get_player(context)
    stats_text = show_stats(player)
    achievements_text = get_achievements_text(context)
    msg = await query.message.reply_text(f"{stats_text}\n\n{achievements_text}")
    asyncio.create_task(delete_after(context, msg.chat_id, msg.message_id, 15))
    return DUNGEON_FLOOR

async def close_stats_in_room(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.delete()
    return DUNGEON_FLOOR

async def empty_game_exit_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat_id
    await query.message.delete()
    keyboard = [[InlineKeyboardButton("🏠 В меню", callback_data='to_menu')]]
    await context.bot.send_message(chat_id=chat_id, text="❌ Вы завершили игру в пустой комнате. До встречи!", reply_markup=InlineKeyboardMarkup(keyboard))
    return GAME_OVER


async def close_stats_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    await query.message.delete()  # удаляем сообщение со статистикой
    return MAIN_MENU  # возвращаемся в состояние главного меню (старое меню остаётся)

async def top_wins_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = get_leaderboard_text("wins", 10)
    await query.edit_message_text(text, parse_mode='Markdown')




# ---------- Основной ConversationHandler ----------
def get_game_conversation_handler():
    return ConversationHandler(
        entry_points=[CommandHandler('start', start_over)],
        states={
            WAITING_FOR_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_name)],
            MAIN_MENU: [CallbackQueryHandler(main_menu_handler, pattern='^(continue_game|new_game|show_stats|leaderboard|exit_game)$')],
            SHOW_STATS: [CallbackQueryHandler(close_stats_handler, pattern='^close_stats$')],
            DUNGEON_FLOOR: [
                CallbackQueryHandler(next_floor, pattern='^next_floor$'),
                CallbackQueryHandler(exit_game_from_dungeon, pattern='^exit_game_from_dungeon$'),
                CallbackQueryHandler(empty_stats_handler, pattern='^empty_stats$'),
                CallbackQueryHandler(empty_game_exit_handler, pattern='^empty_game_exit$'),
                CallbackQueryHandler(close_stats_in_room, pattern='^close_stats_in_room$')
            ],
            IN_BATTLE: [CallbackQueryHandler(battle_handler, pattern='^(battle_attack|battle_heal|battle_exit)$')],
            IN_SHOP: [CallbackQueryHandler(shop_handler, pattern='^(shop_potion|shop_sword|shop_shield|shop_exit_menu)$')],
            SHOP_EXIT_MENU: [
                CallbackQueryHandler(exit_stats_handler, pattern='^exit_stats$'),
                CallbackQueryHandler(exit_next_floor_handler, pattern='^exit_next_floor$'),
                CallbackQueryHandler(exit_game_over_handler, pattern='^exit_game_over$'),
                CallbackQueryHandler(close_exit_menu_stats, pattern='^close_exit_menu_stats$')
            ],
            GAME_OVER: [
                CallbackQueryHandler(game_over_handler, pattern='^to_menu$'),
                CallbackQueryHandler(continue_after_mid_boss_handler, pattern='^continue_after_mid_boss$')
            ],
        },
        fallbacks=[
            CommandHandler('start', start_over),
            CommandHandler('help', help_command),
            CommandHandler('inventory', inventory_command),
            CommandHandler('stats', stats_command),
            CommandHandler('top', top_command),
            CallbackQueryHandler(top_wins_handler, pattern='^top_wins$'),
            CallbackQueryHandler(top_gold_handler, pattern='^top_gold$'),
            CallbackQueryHandler(top_kills_handler, pattern='^top_kills$'),
        ],
        allow_reentry=True
    )