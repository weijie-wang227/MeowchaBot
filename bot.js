import TelegramBot from "node-telegram-bot-api";
import { createClient } from "@supabase/supabase-js";
import dotenv from "dotenv";

dotenv.config();

// --- Config ---
const TOKEN = process.env.BOT_TOKEN;
const SUPABASE_URL = process.env.SUPABASE_URL;
const SUPABASE_KEY = process.env.SUPABASE_KEY;
const STAFF_CHAT_ID = parseInt(process.env.STAFF_CHAT_ID);

const bot = new TelegramBot(TOKEN, { polling: true });
const supabase = createClient(SUPABASE_URL, SUPABASE_KEY);

// --- User flow states (simplified memory) ---
const userStates = new Map();

// --- Start Command ---
bot.onText(/\/start/, async (msg) => {
  const chatId = msg.chat.id;
  const userHandle = msg.from.username || msg.from.first_name;

  // Staff mode
  if (chatId === STAFF_CHAT_ID) {
    bot.sendMessage(chatId, "👋 Welcome staff!\nUse /open_shop to allow ordering");
    return;
  }

  // Check shop status
  const { data } = await supabase.from("status").select("*").limit(1);
  const shopStatus = data[0]?.is_open;

  if (!shopStatus) {
    bot.sendMessage(chatId, "🛑 Shop is closed right now.");
    return;
  }

  // Offer drink options
  const options = {
    reply_markup: {
      inline_keyboard: [
        [{ text: "No Bullshit (Classic Matcha Latte) $4.50", callback_data: "No Bullshit" }],
        [{ text: "La Passione (Matcha Latte with Yuzu) $5.00", callback_data: "La Passione" }],
        [{ text: "Blue Waffle (Matcha Latte with Blueberry) $5.00", callback_data: "Blue Waffle" }]
      ]
    }
  };

  userStates.set(chatId, { userHandle, step: "chooseDrink", free: false });
  bot.sendMessage(chatId, "🍵 Meowcha Matcha is now open! What would you like to order?", options);
});

// --- Handle button presses ---
bot.on("callback_query", async (query) => {
  const chatId = query.message.chat.id;
  const data = query.data;
  const userState = userStates.get(chatId) || {};

  // Step 1: Drink selected
  if (userState.step === "chooseDrink" || !userState.step) {
    userState.drink = data;
    userState.price = data === "No Bullshit" ? 4.5 : 5;
    userState.step = "chooseAddon";
    userStates.set(chatId, userState);

    const addonOptions = {
      reply_markup: {
        inline_keyboard: [
          [{ text: "Vanilla Cold Whisk", callback_data: "Vanilla Cold Whisk" }],
          [{ text: "Oatmilk", callback_data: "Oatmilk" }],
          [{ text: "None", callback_data: "No addon" }]
        ]
      }
    };
    bot.editMessageText(`You chose ${data}. Do you want any add-ons?`, {
      chat_id: chatId,
      message_id: query.message.message_id,
      ...addonOptions
    });
    return;
  }

  // Step 2: Addon selected
  if (userState.step === "chooseAddon") {
    userState.addon = data;
    if (data !== "No addon") userState.price += 1;
    userState.step = "chooseSugar";
    userStates.set(chatId, userState);

    const sugarOptions = {
      reply_markup: {
        inline_keyboard: [
          [{ text: "0%", callback_data: "0" }],
          [{ text: "25%", callback_data: "25" }],
          [{ text: "50%", callback_data: "50" }],
          [{ text: "75%", callback_data: "75" }],
          [{ text: "100%", callback_data: "100" }]
        ]
      }
    };
    bot.editMessageText("What sugar level would you like?", {
      chat_id: chatId,
      message_id: query.message.message_id,
      ...sugarOptions
    });
    return;
  }

  // Step 3: Sugar selected
  if (userState.step === "chooseSugar") {
    userState.sugar = data;
    userState.step = "choosePickup";
    userStates.set(chatId, userState);
    bot.sendMessage(chatId, "📍 Please type your pickup location below 👇");
    return;
  }
});

// --- Handle text replies for pickup/timing ---
bot.on("message", async (msg) => {
  const chatId = msg.chat.id;
  const userState = userStates.get(chatId);
  if (!userState) return;

  if (userState.step === "choosePickup") {
    userState.location = msg.text;
    userState.step = "chooseTiming";
    userStates.set(chatId, userState);
    bot.sendMessage(chatId, "⏰ Please type your pickup timing below 👇");
    return;
  }

  if (userState.step === "chooseTiming") {
    userState.timing = msg.text;
    userState.step = "confirm";
    userStates.set(chatId, userState);

    const { drink, addon, sugar, location, timing, price } = userState;
    const confirmText = `Please confirm your order:\n\nDrink: ${drink}\nAddon: ${addon}\nSugar: ${sugar}%\nPickup: ${location}\nTiming: ${timing}\nPrice: $${price.toFixed(2)}`;

    const options = {
      reply_markup: {
        inline_keyboard: [
          [{ text: "✅ Confirm", callback_data: "confirm" }],
          [{ text: "❌ Cancel", callback_data: "cancel" }]
        ]
      }
    };
    bot.sendMessage(chatId, confirmText, options);
  }
});

// --- Staff Commands ---
bot.onText(/\/open_shop/, async (msg) => {
  if (msg.chat.id !== STAFF_CHAT_ID) return bot.sendMessage(msg.chat.id, "❌ Unauthorized");
  await supabase.from("status").update({ is_open: true }).eq("id", 1);
  bot.sendMessage(msg.chat.id, "✅ Shop is now OPEN!");
});

bot.onText(/\/close_shop/, async (msg) => {
  if (msg.chat.id !== STAFF_CHAT_ID) return bot.sendMessage(msg.chat.id, "❌ Unauthorized");
  await supabase.from("status").update({ is_open: false }).eq("id", 1);
  bot.sendMessage(msg.chat.id, "✅ Shop is now CLOSED!");
});

console.log("Bot running...");

// ----------------- STAFF MODE ----------------- //
async function openShop(msg) {
  const chatId = msg.chat.id;
  if (chatId !== STAFF_CHAT_ID) {
    bot.sendMessage(chatId, "❌ You are not authorized to use this command.");
    return;
  }

  await supabase.from("status").update({ is_open: true }).eq("id", 1);
  bot.sendMessage(chatId, "✅ Shop is now OPEN for orders! \nUse /pending to see pending orders and /close_shop to close shop");
}

async function closeShop(msg) {
  const chatId = msg.chat.id;
  if (chatId !== STAFF_CHAT_ID) {
    bot.sendMessage(chatId, "❌ You are not authorized to use this command.");
    return;
  }

  const { data: pending } = await supabase.from("orders").select("*").eq("status", "pending");

  if (pending.length > 0) {
    bot.sendMessage(chatId, `⚠️ Cannot close shop! There are still ${pending.length} pending orders.`);
    return;
  }

  const opts = {
    reply_markup: {
      inline_keyboard: [
        [{ text: "✅ Confirm Close", callback_data: "confirm_close" }],
        [{ text: "❌ Cancel", callback_data: "cancel_close" }]
      ]
    }
  };
  bot.sendMessage(chatId, "All orders are complete. Do you want to close the shop?", opts);
}

async function confirmClose(query) {
  const chatId = query.message.chat.id;
  await supabase.from("status").update({ is_open: false }).eq("id", 1);

  const { data: orders } = await supabase.from("orders").select("*").eq("status", "done");

  if (!orders || orders.length === 0) {
    bot.editMessageText("✅ Shop closed. No orders were made today.", {
      chat_id: chatId,
      message_id: query.message.message_id
    });
    return;
  }

  const summary = {};
  let totalRevenue = 0;

  for (const order of orders) {
    const drink = order.drink;
    const addon = order.addon || "None";
    const key = addon !== "None" ? `${drink} + ${addon}` : drink;
    summary[key] = (summary[key] || 0) + 1;
    totalRevenue += parseFloat(order.price);
  }

  const summaryText = Object.entries(summary)
    .map(([item, count]) => `${item}: ${count}`)
    .join("\n");

  const text = `✅ Shop is now CLOSED.\n\nOrders summary:\n${summaryText}\n\nTotal revenue: $${totalRevenue.toFixed(2)}`;
  bot.editMessageText(text, { chat_id: chatId, message_id: query.message.message_id });

  await supabase.from("orders").update({ status: "counted" }).eq("status", "done");
}

async function cancelClose(query) {
  const chatId = query.message.chat.id;
  bot.editMessageText("❌ Shop close canceled. Shop remains open.", {
    chat_id: chatId,
    message_id: query.message.message_id
  });
}

async function pendingOrders(msg) {
  const chatId = msg.chat.id;
  if (chatId !== STAFF_CHAT_ID) {
    bot.sendMessage(chatId, "❌ You are not authorized to use this command.");
    return;
  }

  const { data: orders } = await supabase.from("orders").select("*").eq("status", "pending");
  if (!orders || orders.length === 0) {
    bot.sendMessage(chatId, "No pending orders right now.");
    return;
  }

  const keyboard = orders.map(order => [
    { text: `${order.timing} - @${order.user_handle || "NoHandle"}`, callback_data: `order_${order.id}` }
  ]);

  bot.sendMessage(chatId, "📋 Select an order to view details:", {
    reply_markup: { inline_keyboard: keyboard }
  });
}

async function showOrderDetails(query) {
  const orderId = parseInt(query.data.replace("order_", ""));
  const { data: orders } = await supabase.from("orders").select("*").eq("id", orderId);
  const order = orders?.[0];

  if (!order) {
    bot.editMessageText("Order not found.", { chat_id: query.message.chat.id, message_id: query.message.message_id });
    return;
  }

  const text = `Order Details:\nUser: @${order.user_handle}\nDrink: ${order.drink}\nAddon: ${order.addon}\nSugar: ${order.sugar}%\nPickup: ${order.location}\nTiming: ${order.timing}\nPrice: $${order.price.toFixed(2)}`;
  const keyboard = [
    [{ text: "⬅️ Return", callback_data: "return" }],
    [{ text: "✅ Order Done", callback_data: `done_${order.id}` }]
  ];

  bot.editMessageText(text, {
    chat_id: query.message.chat.id,
    message_id: query.message.message_id,
    reply_markup: { inline_keyboard: keyboard }
  });
}

async function handleOrderAction(query) {
  const chatId = query.message.chat.id;

  if (query.data.startsWith("done_")) {
    const orderId = parseInt(query.data.replace("done_", ""));
    const { data: orders } = await supabase.from("orders").select("*").eq("id", orderId);
    const order = orders?.[0];

    if (order) {
      await supabase.from("orders").update({ status: "done" }).eq("id", orderId);
      bot.editMessageText(`✅ Order #${order.id} marked as done!`, {
        chat_id: chatId,
        message_id: query.message.message_id
      });

      bot.sendMessage(order.user_chat_id, `Your order for ${order.drink} ${order.addon || ""} ${order.sugar}% is ready!\nPlease pick it up at ${order.location}.`);
      pendingOrders({ chat: { id: chatId } });
    }
  } else if (query.data === "return") {
    pendingOrders({ chat: { id: chatId } });
  } else if (query.data === "confirm_close") {
    confirmClose(query);
  } else if (query.data === "cancel_close") {
    cancelClose(query);
  }
}

// ----------------- MAIN ----------------- //
bot.onText(/\/start/, startOrder);
bot.onText(/\/open_shop/, openShop);
bot.onText(/\/close_shop/, closeShop);
bot.onText(/\/pending/, pendingOrders);

// Handle callback queries
bot.on("callback_query", async (query) => {
  if (query.data.startsWith("order_")) {
    await showOrderDetails(query);
  } else if (
    ["confirm_close", "cancel_close", "return"].includes(query.data) ||
    query.data.startsWith("done_")
  ) {
    await handleOrderAction(query);
  } else if (query.data.startsWith("addon_")) {
    await chooseAddon(query);
  }
});

