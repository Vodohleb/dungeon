from telegram.ext import Application, CommandHandler
from handlers import get_game_conversation_handler, start_over, help_command, inventory_command, stats_command

TOKEN = '8636433558:AAHfPpM_4zcyOWUDt4NxNRIM3HeEXXM24No'

async def error_handler(update, context):
    print(f"Ошибка: {context.error}")
    if update and hasattr(update, 'effective_message') and update.effective_message:
        await update.effective_message.reply_text("⚠️ Произошла ошибка. Попробуйте снова /start")

#Этот фрагмент кода — точка входа в бота. Он создаёт и запускает экземпляр приложения, которое будет обрабатывать сообщения от Telegram.
if __name__ == '__main__':
    app = Application.builder().token(TOKEN).build()
    app.add_error_handler(error_handler)
    app.add_handler(get_game_conversation_handler())
    app.add_handler(CommandHandler('start', start_over))
    app.add_handler(CommandHandler('help', help_command))
    app.add_handler(CommandHandler('inventory', inventory_command))
    app.add_handler(CommandHandler('stats', stats_command))
    print("Бот запущен ✅")
    app.run_polling()