import os
import telebot

# 1. Ilagay dito yung token galing sa @BotFather
BOT_TOKEN = "9202460729:AAEvgXGuVqrlKJ_MhS0dLabTm33vwXTE1JE"

# 2. Target folder base sa screenshot mo
SAVE_FOLDER = "/storage/emulated/0/Telegram"

# Gawin yung folder kung wala pa
os.makedirs(SAVE_FOLDER, exist_ok=True)

bot = telebot.TeleBot(BOT_TOKEN)


@bot.message_handler(commands=['start'])
def send_welcome(message):
    bot.reply_to(
        message,
        "👋 Hello! I-send mo lang yung `.txt` file bilang Document at auto-download ko sa `/storage/emulated/0/Telegram`."
    )


@bot.message_handler(content_types=['document'])
def handle_txt_file(message):
    doc = message.document
    file_name = doc.file_name or "file.txt"

    # Check kung .txt file
    if not file_name.lower().endswith('.txt'):
        bot.reply_to(message, "⚠️ `.txt` file lang ang pwedeng i-send.")
        return

    try:
        bot.reply_to(message, f"⏳ Downloading `{file_name}`...")

        # Kunin ang file mula sa Telegram servers
        file_info = bot.get_file(doc.file_id)
        downloaded_file = bot.download_file(file_info.file_path)

        # Buuin yung save path
        save_path = os.path.join(SAVE_FOLDER, file_name)

        # I-save sa Telegram folder
        with open(save_path, 'wb') as new_file:
            new_file.write(downloaded_file)

        bot.reply_to(
            message,
            f"✅ **Saved!**\n📁 `{save_path}`"
        )

    except Exception as e:
        bot.reply_to(message, f"❌ Error: `{e}`")


print("🤖 Bot is running... I-send ang .txt files sa bot.")
bot.infinity_polling()