from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, Bot
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    ConversationHandler, MessageHandler, filters, ContextTypes
)
from supabase import create_client
import os
from dotenv import load_dotenv

load_dotenv()
# --- Config ---
TOKEN = os.getenv("BOT_TOKEN")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
STAFF_CHAT_ID = int(os.getenv("STAFF_CHAT_ID"))
print(STAFF_CHAT_ID)
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
bot = Bot(token=TOKEN)

# --- States ---
CHOOSE_DRINK, CHOOSE_ADDON, CHOOSE_SUGAR, CHOOSE_PICKUP, CHOOSE_TIMING, CONFIRM, DONE = range(7)
VIEW_ORDERS, VIEW_ORDER_DETAIL = range(2)

# ----------------- USER MODE ----------------- #
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    context.user_data["free"] = False

    if chat_id == STAFF_CHAT_ID:
        await update.message.reply_text("👋 Welcome staff!\nUse /open_shop to allow ordering")
        return

    response = supabase.table("status").select("*").limit(1).execute()
    shop_status = response.data[0]["is_open"]

    if not shop_status:
        await update.message.reply_text(f"Chat ID: {chat_id}")
        return ConversationHandler.END
    # User mode ordering flow
    keyboard = [
        [InlineKeyboardButton("No bullshit (Classic Matcha Latte) $4.50", callback_data="No Bullshit")],
        [InlineKeyboardButton("La Passione (Matcha Latte with Yuzu) $5.00", callback_data="La Passione")],
        [InlineKeyboardButton("Blue Waffle (Matcha Latte with Blueberry) $5.00", callback_data="Blue Waffle")],
        [InlineKeyboardButton(" $5.00", callback_data="")]
    ]
    user = update.effective_user
    context.user_data["user_handle"] = user.username or user.first_name
    
    query = supabase.table("orders").select("*", count="exact").eq("status", "pending").eq("user_chat_id", chat_id).execute()
    count = query.count

    if count % 4 == 3:
        context.user_data["free"] = True
        await update.message.reply_text("Enjoy your free drink! What would you like?", 
                                        reply_markup=InlineKeyboardMarkup(keyboard))
    else:
        await update.message.reply_text("🍵 Meowcha Matcha is now open! What would you like to order?",
                                    reply_markup=InlineKeyboardMarkup(keyboard))
    return CHOOSE_ADDON

async def choose_addon(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["drink"] = query.data
    context.user_data["price"] = 4.5 if query.data == "No Bullshit" else 5

    keyboard = [
        [InlineKeyboardButton("Vanilla Cold Whisk", callback_data="Vanilla cold whisk")],
        [InlineKeyboardButton("Oatmilk", callback_data="Oatmilk")],
        [InlineKeyboardButton("None", callback_data="No addon")]
    ]
    await query.edit_message_text(
        text=f"You chose {query.data}. Do you want any add-ons?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CHOOSE_SUGAR

async def choose_sugar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["addon"] = query.data
    if context.user_data["addon"] != "No addon":
        context.user_data["price"] += 1

    keyboard = [
        [InlineKeyboardButton("0%", callback_data="0")],
        [InlineKeyboardButton("25%", callback_data="25")],
        [InlineKeyboardButton("50%", callback_data="50")],
        [InlineKeyboardButton("75%", callback_data="75")],
        [InlineKeyboardButton("100%", callback_data="100")]
    ]
    await query.edit_message_text(
        text=f"You chose: {context.user_data['addon']} {context.user_data['drink']}. "
             "What sugar level would you like?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return CHOOSE_PICKUP

async def choose_pickup(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data["sugar"] = query.data

    await query.message.reply_text("📍 Please type your pickup location below 👇")
    return CHOOSE_TIMING

async def choose_timing(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["location"] = update.message.text
    await update.message.reply_text("⏰ Please type your pickup timing below 👇")
    return CONFIRM

async def confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["timing"] = update.message.text
    drink, addon, sugar = context.user_data["drink"], context.user_data["addon"], context.user_data["sugar"]
    if context.user_data["free"]:
        context.user_data["price"] = 0
    location, timing, price = (context.user_data["location"], context.user_data["timing"], context.user_data["price"])

    keyboard = [
        [InlineKeyboardButton("✅ Confirm", callback_data="confirm")],
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel")]
    ]

    await update.message.reply_text(
        f"Please confirm your order:\n\n"
        f"Drink: {drink}\n"
        f"Addon: {addon}\n"
        f"Sugar: {sugar}%\n"
        f"Pickup: {location}\n"
        f"Timing: {timing}\n"
        f"Price: ${price:.2f}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )
    return DONE

async def done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "confirm":
        drink, addon, sugar, price = context.user_data["drink"], context.user_data["addon"], context.user_data["sugar"], context.user_data["price"]
        location, timing, user_handle = context.user_data["location"], context.user_data["timing"], context.user_data["user_handle"]
        user_chat_id = query.message.chat.id

        await query.edit_message_text(
            f"✅ Order confirmed!\n\n{drink} with {addon}, {sugar}% sugar.\nPickup at {location} around {timing}."
        )

        data = {
            "user_chat_id": user_chat_id,
            "user_handle": user_handle,
            "drink": drink,
            "addon": addon,
            "sugar": sugar,
            "price": price,
            "location": location,
            "timing": timing,
            "status": "pending",
        }
        response = supabase.table("orders").insert(data).execute()
        order_id = response.data[0]["id"]
        
        # Notify staff group
        text = (
            f"📢 New Order Alert!\n\n"
            f"Order ID: {order_id}\n"
            f"User: @{user_handle}\n"
            f"Drink: {drink}\n"
            f"Addon: {addon}\n"
            f"Sugar: {sugar}%\n"
            f"Pickup: {location}\n"
            f"Timing: {timing}\n"
            f"Price: ${price:.2f}"
        )
        await bot.send_message(chat_id=STAFF_CHAT_ID, text=text)
        
        db_query = supabase.table("orders").select("*", count="exact").eq("status", "pending").eq("user_chat_id", user_chat_id).execute()
        count = db_query.count
        if count % 4 == 3:
            await query.message.reply_text(f"✅ Order received: {drink}. Your order ID is {order_id}\n"
                                       f"Please paynow to 86716281\n\nUse /start to order your free drink!")
        elif count % 4 == 0 and count > 0:
            await query.message.reply_text(f"✅ Order received: {drink}. Your order ID is {order_id}\n"
                                       f"Enjoy your free drink\n\nUse /start to order again")
        else:
            await query.message.reply_text(f"✅ Order received: {drink}. Your order ID is {order_id}\n"
                                       f"Please paynow to 86716281\n\nUse /start to order again\n"
                                       f"Order {3-count%4} more to get a free drink!")
    else:
        await query.message.reply_text("❌ Order cancelled.")

    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("❌ Order cancelled.")
    return ConversationHandler.END

# ----------------- STAFF MODE ----------------- #
async def open_shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.chat.id != STAFF_CHAT_ID:
        await update.message.reply_text("❌ You are not authorized to use this command.")
        return
    
    supabase.table("status").update({"is_open": True}).eq("id", 1).execute()
    await update.message.reply_text("✅ Shop is now OPEN for orders! \n Use /pending to see pending orders and /close_shop to close shop")

async def close_shop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.chat.id != STAFF_CHAT_ID:
        await update.message.reply_text("❌ You are not authorized to use this command.")
        return
    
    # Check pending orders
    pending = supabase.table("orders").select("*").eq("status", "pending").execute().data

    if pending:
        await update.message.reply_text(
            f"⚠️ Cannot close shop! There are still {len(pending)} pending orders."
        )
        return

    # Ask for confirmation
    keyboard = [
        [InlineKeyboardButton("✅ Confirm Close", callback_data="confirm_close")],
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel_close")]
    ]
    await update.message.reply_text(
        "All orders are complete. Do you want to close the shop?",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def confirm_close(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    # Close the shop
    supabase.table("status").update({"is_open": False}).eq("id", 1).execute()

    # Fetch all completed orders
    response = supabase.table("orders").select("*").eq("status", "done").execute()
    orders = response.data

    if not orders:
        await query.edit_message_text("✅ Shop closed. No orders were made today.")
        return

    # Aggregate summary for drinks and add-ons
    summary = {}
    total_revenue = 0
    for order in orders:
        drink = order["drink"]
        addon = order.get("addon", "None")
        key = f"{drink} + {addon}" if addon != "None" else drink
        summary[key] = summary.get(key, 0) + 1
        total_revenue += float(order["price"])

    # Prepare summary text
    summary_text = "\n".join([f"{item}: {count}" for item, count in summary.items()])

    # Display summary
    await query.edit_message_text(
        f"✅ Shop is now CLOSED.\n\nOrders summary:\n{summary_text}\n\n"
        f"Total revenue: ${total_revenue:.2f}"
    )

    supabase.table("orders").update({"status": "counted"}).eq("status", "done").execute() 


async def cancel_close(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("❌ Shop close canceled. Shop remains open.")


async def pending_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message:
        chat_id = update.message.chat.id
    elif update.callback_query:
        chat_id = update.callback_query.message.chat.id
    else:
        return
    
    if chat_id != STAFF_CHAT_ID:
        await update.message.reply_text("❌ You are not authorized to use this command.")
        return
    
    response = supabase.table("orders").select("*").eq("status", "pending").execute()
    orders = response.data

    if not orders:
        if update.callback_query:
            await update.callback_query.edit_message_text("No pending orders right now.")
        elif update.message:
            await update.message.reply_text("No pending orders right now.")
        return

    context.user_data["orders"] = orders

    # Create buttons for each order
    keyboard = [
        [InlineKeyboardButton(f"{order['timing']} - @{order.get('user_handle','NoHandle')}",
                              callback_data=f"order_{order['id']}")]
        for order in orders
    ]

    text = "📋 Select an order to view details:"

    if update.callback_query:
        await update.callback_query.edit_message_text(
            text=text, reply_markup=InlineKeyboardMarkup(keyboard)
        )
    elif update.message:
        await update.message.reply_text(
            text=text, reply_markup=InlineKeyboardMarkup(keyboard)
        )

    return VIEW_ORDERS


async def show_order_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    order_id = int(query.data.replace("order_", ""))
    order = next((o for o in context.user_data["orders"] if o["id"] == order_id), None)

    if not order:
        await query.edit_message_text("Order not found.")
        return VIEW_ORDERS

    context.user_data["current_order"] = order
    price = float(order.get("price", 0))
    text = (
        f"Order Details:\n"
        f"User: @{order.get('user_handle','No handle')}\n"
        f"Drink: {order['drink']}\n"
        f"Addon: {order.get('addon','None')}\n"
        f"Sugar: {order.get('sugar','0')}%\n"
        f"Pickup: {order['location']}\n"
        f"Timing: {order['timing']}\n"
        f"Price: ${price:.2f}"
    )
    keyboard = [
        [InlineKeyboardButton("⬅️ Return", callback_data="return")],
        [InlineKeyboardButton("✅ Order Done", callback_data="done")]
    ]
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard))

    return VIEW_ORDER_DETAIL

async def handle_order_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    action = query.data
    order = context.user_data.get("current_order")

    if not order:
        await query.edit_message_text("Order not found.")
        return VIEW_ORDERS

    if action == "return":
        return await pending_orders(update, context)
    elif action == "done":
        supabase.table("orders").update({"status": "done"}).eq("id", order["id"]).execute()
        await query.edit_message_text(f"✅ Order #{order['id']} marked as done!")
        text = (
            f"Your Order for:\n"
            f"{order['drink']} {order.get('addon','None')} {order.get('sugar','0')}% is ready\n"
            f"Please pick it up at {order['location']}\n"
        )
        await bot.send_message(chat_id=order.get("user_chat_id"), text=text)
        return await pending_orders(update, context)

# ----------------- MAIN ----------------- #
def main():
    app = Application.builder().token(TOKEN).build()

    # User conversation
    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            CHOOSE_ADDON: [CallbackQueryHandler(choose_addon)],
            CHOOSE_SUGAR: [CallbackQueryHandler(choose_sugar)],
            CHOOSE_PICKUP: [CallbackQueryHandler(choose_pickup)],
            CHOOSE_TIMING: [MessageHandler(filters.TEXT & ~filters.COMMAND, choose_timing)],
            CONFIRM: [MessageHandler(filters.TEXT & ~filters.COMMAND, confirm)],
            DONE: [CallbackQueryHandler(done)],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        per_message=False,
    )

    app.add_handler(conv_handler)

    # Staff commands
    app.add_handler(CommandHandler("pending", pending_orders))
    app.add_handler(CallbackQueryHandler(show_order_details, pattern="^order_"))
    app.add_handler(CallbackQueryHandler(handle_order_action, pattern="^(return|done)$"))

    app.add_handler(CommandHandler("open_shop", open_shop))
    app.add_handler(CommandHandler("close_shop", close_shop))
    app.add_handler(CallbackQueryHandler(confirm_close, pattern="^confirm_close$"))
    app.add_handler(CallbackQueryHandler(cancel_close, pattern="^cancel_close$"))

    app.run_polling()

if __name__ == "__main__":
    main()
