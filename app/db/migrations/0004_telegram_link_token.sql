-- Onboarding wizard's Telegram deep-link auto-capture (Section 7 — "the
-- one place merchants will get stuck"). A recipient without a
-- telegram_chat_id gets a one-time token; the merchant clicks
-- https://t.me/<bot>?start=<token>, the bot's webhook receives the /start
-- update and resolves it back to this recipient, capturing chat_id
-- without the merchant ever typing a raw numeric ID.

alter table recipients add column telegram_link_token text unique;
