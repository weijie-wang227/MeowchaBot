from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes
from supabase import create_client
import asyncio

# --- Supabase config ---
SUPABASE_URL = "https://qhvzbeffnihlxnenoewj.supabase.co"
SUPABASE_KEY = "sb_secret_UZLHNfCfHLjNP6XIDJAAMg_-fH76eRF"

STAFF_CHAT_ID = -1002957546078
TOKEN = "7960666352:AAFdOZMRh9Kla88JdIGDe_UPz4AIze58kFU"
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

# --- Bot states ---
VIEW_ORDERS, VIEW_ORDER_DETAIL = range(2)

# --- Start command ---
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.message.chat.id
    print("Chat ID:", chat_id)
    await update.message.reply_text(f"Hello! Your chat ID is {chat_id}")
    # await update.message.reply_text("Welcome, staff! Use /pending to view pending orders.")

# --- Show pending orders ---
async def pending_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    response = supabase.table("orders").select("*").eq("status", "pending").execute()
    orders = response.data

    if not orders:
        await update.message.reply_text("No pending orders right now.")
        return

    context.user_data["orders"] = orders

    # Create a button for each order showing timing + user handle
    keyboard = []
    for order in orders:
        handle = order.get("user_handle", "No handle")
        text = f"{order['timing']} - @{handle}"
        keyboard.append([InlineKeyboardButton(text, callback_data=f"order_{order['id']}")])

    await update.message.reply_text(
        "Select an order to view details:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return VIEW_ORDERS

# --- Show full order details ---
async def show_order_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    order_id = int(query.data.replace("order_", ""))

    # Find the selected order
    orders = context.user_data["orders"]
    order = next((o for o in orders if o["id"] == order_id), None)
    if not order:
        await query.edit_message_text("Order not found.")
        return VIEW_ORDERS

    context.user_data["current_order"] = order

    text = (
        f"Order Details:\n"
        f"User: @{order.get('user_handle', 'No handle')}\n"
        f"Drink: {order['drink']}\n"
        f"Addon: {order.get('addon', 'None')}\n"
        f"Sugar: {order.get('sugar', '0')}%\n"
        f"Pickup: {order['location']}\n"
        f"Timing: {order['timing']}\n"
        f"Price: ${order['price']:.2f}"
    )

    keyboard = [
        [InlineKeyboardButton("⬅️ Return", callback_data="return")],
        [InlineKeyboardButton("✅ Order Done", callback_data="done")]
    ]

    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))
    return VIEW_ORDER_DETAIL

# --- Handle order actions ---
async def handle_order_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data
    order = context.user_data.get("current_order")

    if not order:
        await query.edit_message_text("Order not found.")
        return VIEW_ORDERS

    if action == "return":
        return await pending_orders(update, context)  # back to order list
    elif action == "done":
        # Mark as done in Supabase
        supabase.table("orders").update({"status": "done"}).eq("id", order["id"]).execute()
        await query.edit_message_text(f"✅ Order #{order['id']} marked as done!")
        return await pending_orders(update, context)  # refresh order list



# --- Main ---
def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("pending", pending_orders))
    app.add_handler(CallbackQueryHandler(show_order_details, pattern="^order_"))
    app.add_handler(CallbackQueryHandler(handle_order_action, pattern="^(return|done)$"))

    app.run_polling()

if __name__ == "__main__":
    main()