# @xbirrbot – Complete Product Specification Document (PSD) v2.0
**Target: Ethiopian users | Payment: Telebirr + CBE | Manual verification & payout**
**Bot handle: @xbirrbot | Announcements: @xbirrannounce | Proof: @xbirrproof**
**Language: English (primary) + Amharic (bilingual-ready) | Timezone: EAT (UTC+3, 12hr AM/PM)**
**Scope: Friends & family soft launch → national scale**

---

## Table of Contents

1. [Bot Identity & Core Philosophy](#1-bot-identity--core-philosophy)
2. [Global Design Patterns (DRY/KISS)](#2-global-design-patterns-drykiss)
3. [Global Navigation & Persistent Menu](#3-global-navigation--persistent-menu)
4. [/start & Onboarding Flow](#4-start--onboarding-flow)
5. [Profile Screen](#5-profile-screen)
6. [Wallet, Deposit & Withdraw Flows](#6-wallet-deposit--withdraw-flows)
7. [Lottery Flow](#7-lottery-flow)
8. [Premium Jackpot Flow](#8-premium-jackpot-flow)
9. [Games Lobby](#9-games-lobby)
10. [XO Game Flow (Random & Friend Invite)](#10-xo-game-flow-random--friend-invite)
11. [Rock-Paper-Scissors Flow](#11-rock-paper-scissors-flow)
12. [Number Guess Flow](#12-number-guess-flow)
13. [Referral System](#13-referral-system)
14. [Leaderboard & Streaks](#14-leaderboard--streaks)
15. [XCoin — In-Bot Currency](#15-xcoin--in-bot-currency)
16. [Proof & Transparency Channel](#16-proof--transparency-channel)
17. [Support & Help Center](#17-support--help-center)
18. [Admin-Only Flows](#18-admin-only-flows)
19. [Notifications & Background Events](#19-notifications--background-events)
20. [Edge Cases & Error States](#20-edge-cases--error-states)
21. [Legal & Trust Layer](#21-legal--trust-layer)
22. [Core UX Principles](#22-core-ux-principles)
23. [MVP Phased Rollout (Week 1–4)](#23-mvp-phased-rollout-week-14)

---

## 1. Bot Identity & Core Philosophy

### 1.1 What @xbirrbot Is
A Telegram-native gaming and lottery platform built exclusively for Ethiopians. Users pay entry fees via Telebirr or CBE, the bot verifies payments via TxID, and the admin manually pays winners within 24 hours. The platform combines skill games, luck-based lottery, real cash payouts, and an in-bot rewards currency called **XCoin**.

### 1.2 User Identity — Primary Key
- Every user is identified internally by their **Telegram `user_id`** (a permanent integer, never changes).
- `@username` is used for display only and is treated as optional — many Ethiopian Telegram users have no username.
- Display name priority: `@username` if set → `First + Last name` → `First name` → `User #[user_id]`
- All lookups, referrals, session tracking, fraud checks, and database records use `user_id` as the primary key.

### 1.3 In-Bot Currency: XCoin 🪙
- **XCoin** is xbirr's branded in-bot point currency.
- Used for: streak rewards, referral bonuses, spin rewards (future), choosing to keep winnings in-bot instead of cashing out.
- XCoin ≠ ETB. 1 XCoin < 1 ETB in real value. Conversion rate set by admin (e.g. 2 XCoins = 1 ETB equivalent in bot credit).
- XCoins can be used to enter lottery pools and games instead of paying real ETB (once balance converted or accumulated).
- XCoins are **not withdrawable** as cash — they are spend-in-bot only.

### 1.4 Revenue Model (Bot Owner — Not Shown to Users)
- **Random match games:** Bot takes 10% of pot → winner gets 90% as ETB cash or XCoins (choice).
- **Friend invite games:** Bot takes 10% → winner gets 8 ETB cash OR 10 XCoins (choice). Friend invite mode intentionally rewards XCoins more to encourage in-bot retention.
- **Lottery pools:** Bot takes 10% of total pot before prize calculation.
- **Premium Jackpot:** Bot takes 10% of total pot, then 700 ETB subtracted for Telegram Premium purchase; remainder is cash prize.
- Referral XCoins and streak XCoins are funded from platform fee income.

### 1.5 Brand Voice
- Friendly, exciting, trustworthy — never pushy or gambling-coded.
- Max 5 lines of text + buttons per message. Never walls of text.
- Emoji: heavy but clean. One per line, not mid-sentence clutter.
- Bilingual: English primary. Amharic for emotional peaks (wins, streaks, welcome).
- Time always shown as: **12:00 PM EAT** format (12hr with AM/PM, East Africa Time).

### 1.6 The Trust Triangle
Every screen reinforces one or more of:
1. **Transparency** — proof channel, masked real winners, live pot counter.
2. **Fairness** — same entry fee for all, verifiable random draws.
3. **Safety** — manual payout within 24h, admin reachable, no hidden fees.

---

## 2. Global Design Patterns (DRY/KISS)

> These are reusable interaction patterns referenced throughout this document. Every game, lottery join, and payout follows these templates — never duplicated with different logic.

### 2.1 Pattern: PAYMENT GATE
Used any time a user tries to do something requiring an entry fee (join lottery, start game, etc.).

**Trigger:** User initiates an action that costs ETB.

**Step 1 — Balance check (silent, internal):**
- If user's balance ≥ entry fee → jump straight to Balance Confirm screen (skip deposit).
- If user's balance < entry fee → show Payment Options screen.

**Payment Options screen:**
```
💰 Entry fee: [X] ETB

How would you like to pay?
Your balance: [Y] ETB
```
```
[ 💳 Pay via Telebirr ]
[ 🏦 Pay via CBE ]
[ ❌ Cancel ]
```
If balance > 0 but not enough, also show:
```
[ 🪙 Use balance ([Y] ETB) + top up [X-Y] ETB ]
```

**Balance Confirm screen (when balance is sufficient):**
```
💰 Use balance?

Entry fee: [X] ETB
Your balance: [Y] ETB → after: [Y-X] ETB

Confirm?
```
```
[ ✅ Confirm ]   [ ❌ Cancel ]
```

**After "Pay via Telebirr/CBE" is chosen → show Payment Instructions (see Section 6.2) → user enters TxID → Verification (see Section 6.3) → on success → return to the action that triggered the gate.**

**Key rule:** The Payment Gate is the single place where TxID entry and verification happen. No flow ever re-implements its own payment verification logic.

---

### 2.2 Pattern: PAYOUT CHOICE
Used after every win (game win, lottery win, jackpot win).

**Win screen always includes this choice:**
```
🏆 You won [X] ETB!

How would you like to receive it?
```
```
[ 💵 Cash payout (sent within 24h) ]
[ 🪙 Add to XCoin balance (+ [X × rate] XCoins) ]
```
- Cash: marks payout as pending → admin sends to Telebirr/CBE → proof posted.
- XCoin: instantly credited to in-bot balance. No admin action needed.
- User must have a linked Telebirr or CBE account to choose cash. If not linked:
```
⚠️ No payout method linked.
Link Telebirr or CBE in 👤 Profile first, or receive as XCoins now.
```
```
[ 🪙 Take as XCoins ]   [ 👤 Link account first ]
```

---

### 2.3 Pattern: TxID ENTRY & VERIFICATION
Used by Payment Gate and direct deposits.

**Step 1:** Bot prompts:
```
Please enter your Transaction ID (TxID):
(Copy it exactly from your Telebirr SMS or CBE notification)
Example: TELE20260316XXXXX
```
→ User sends TxID as free text.

**Step 2:** Bot shows:
```
⏳ Verifying payment...
(Usually 5–15 seconds)
```

**Step 3 outcomes:**
- ✅ Success → proceed with the triggering action (join lottery, enter game queue, credit balance).
- ❌ Failure → show error with reason + retry/support buttons (see Section 20.1).
- ⚠️ Duplicate TxID → block + explain.

---

### 2.4 Pattern: USER DISPLAY NAME
Used everywhere a user's name appears.

Resolution order (always):
1. `@username` (if the user has set one in Telegram)
2. `First name + Last name` (from Telegram profile)
3. `First name` only
4. `User #[user_id]`

In public-facing announcements (channels, leaderboards): always mask to first 3 chars + `***`.
Example: `@gem***` or `Geme***`

In private messages to that user: use their actual display name.

---

### 2.5 Pattern: BACK / CANCEL RULE
- Every non-root screen has a `[ 🔙 Back ]` inline button returning to the immediate parent screen.
- Every multi-step flow (payment, game join, onboarding) has a `[ ❌ Cancel ]` inline button that aborts the flow and returns to the main menu.
- `/cancel` command always works at any depth → returns to main menu.
- No dead ends — ever.

---

## 3. Global Navigation & Persistent Menu

### 3.1 Persistent ReplyKeyboard
Shown after `/start` (if onboarded) and after every completed major action.

```
[ 🎲 Games ]        [ 🎟 Lottery ]
[ 👤 Profile ]      [ 💰 Wallet ]
[ 🏆 Leaderboard ]  [ 👥 Invite Friends ]
[ ℹ️ Help & Rules ] [ 📸 Proof Channel ]
```

- 2 buttons per row; always visible when not inside an active game board.
- Tapping any button goes directly to that section's main screen.
- After active game ends: game board keyboard is replaced by this persistent menu.

### 3.2 Universal Commands

| Command | Action |
|---|---|
| `/start` | Welcome (new) or main menu (returning); also handles deep links (referral, game invite) |
| `/menu` | Force-shows main menu immediately |
| `/profile` | Jump to profile |
| `/wallet` | Jump to wallet |
| `/lottery` | Jump to lottery lobby |
| `/games` | Jump to games lobby |
| `/help` | Jump to help center |
| `/cancel` | Abort current flow → main menu |
| `/language` | Language picker (EN / አማርኛ) |

> `/start` with a `ref_[user_id]` parameter handles referral attribution.
> `/start` with a `game_[token]` parameter handles XO friend invite deep links.

---

## 4. /start & Onboarding Flow

### 4.1 Entry Logic (Silent Check)

On every `/start`:
- Bot checks: is `user_id` already in database?
  - **Yes (returning user):** skip to Section 4.7.
  - **No (new user):** begin onboarding from 4.2.
- Also check for deep link parameters in the start payload:
  - `ref_[user_id]` → store referrer's user_id against this new user's record before proceeding.
  - `game_[token]` → store pending game invite token; resolve after onboarding completes.

---

### 4.2 Welcome & Language Selection

```
🎉 Welcome to xbirr!
ወደ xbirr እንኳን ደህና መጡ!

Ethiopia's gaming & lottery bot.
Win real birr — all inside Telegram. 🇪🇹

Choose your language / ቋንቋዎን ይምረጡ:
```
```
[ 🇬🇧 English ]   [ 🇪🇹 አማርኛ ]
```
→ Language saved to user record. All subsequent messages in chosen language.

---

### 4.3 How It Works — 3-Step Inline Carousel

**Screen 1/3:**
```
📖 How xbirr works (1/3)

💸 Step 1: Pay via Telebirr or CBE
Send money, enter the TxID here — verified instantly.
```
```
[ Next → ]   [ Skip intro ]
```

**Screen 2/3:**
```
🎲 How xbirr works (2/3)

🏆 Step 2: Play or join a lottery
Challenge players in XO, RPS, Number Guess — or buy lottery tickets!
```
```
[ ← Back ]   [ Next → ]   [ Skip intro ]
```

**Screen 3/3:**
```
🤑 How xbirr works (3/3)

💵 Step 3: Win & get paid
Winners get cash within 24h, or keep winnings as XCoins 🪙
All proofs posted on @xbirrproof.
```
```
[ ← Back ]   [ ✅ Got it — let's go! ]
```

---

### 4.4 Payout Method Setup (Combined Step)

```
📲 Set up your payout method
This is where your winnings will be sent.

Choose your preferred method:
(You can add or change both later in 👤 Profile)
```
```
[ 💳 Telebirr number ]
[ 🏦 CBE bank account ]
[ ⏭ Skip for now ]
```

**Branch A — Telebirr chosen:**
```
💳 Enter your Telebirr number:
(Ethiopian number only: 09XXXXXXXX or +2519XXXXXXXX)
```
→ User types number → validate format → on valid:
```
✅ Telebirr linked: 09XXXXXXXX
You can change this anytime in 👤 Profile.
```
→ Proceed to 4.5.

**Branch B — CBE chosen:**
```
🏦 Enter your CBE account number:
(13-digit CBE account number)
```
→ User types → save → on valid:
```
✅ CBE account linked: 100XXXXXXXXXX
You can change this anytime in 👤 Profile.
```
→ Proceed to 4.5.

**Branch C — Skip:**
→ Proceed directly to 4.5. User is reminded to link a payout method before cashing out.

**Validation errors:**
- Invalid Telebirr format: "⚠️ Invalid format. Enter a valid Ethiopian number (09XXXXXXXX)."
- Invalid CBE format: "⚠️ CBE account numbers are 13 digits. Please check and try again."

---

### 4.5 Onboarding Complete — First Main Menu

```
🎊 You're all set, [Display Name]!
ሁሉም ነገር ዝግጁ ነው!

Balance: 0 ETB  |  XCoins: 0 🪙

💡 Tip: Deposit any amount ≥5 ETB to start playing!
```
→ Persistent ReplyKeyboard shown. Onboarding complete.

**If user arrived via referral link** (ref param detected in 4.1): silent note in DB. Reward fires only after their first 5 ETB+ entry is verified (see Section 13).

**If user arrived via game invite link** (game param detected in 4.1): after onboarding completes → show game invite resolution screen (see Section 10.5).

---

### 4.6 New User — No Payout Method Warning

Any time a user without a linked payout method tries to request a cash payout (win, withdraw):
```
⚠️ No payout method linked.

To receive cash, link your Telebirr or CBE first.
XCoins are always available without linking.
```
```
[ 💳 Link Telebirr ]   [ 🏦 Link CBE ]   [ 🪙 Take as XCoins ]
```

---

### 4.7 Returning User — /start Response

```
👋 Welcome back, [Display Name]!

Balance: [X] ETB  |  XCoins: [Y] 🪙
Streak: [N] days 🔥

What's next?
```
→ Persistent ReplyKeyboard shown. No re-onboarding.

---

## 5. Profile Screen

### 5.1 Main Profile Screen

```
👤 Profile

Name: [Display Name]
ID: #[user_id]
Telebirr: 09XXXXXXXX ✅   (or ❌ Not linked)
CBE: 100XXXXXXXXXX ✅     (or ❌ Not linked)

━━━━━━━━━━━━━
📊 Stats
Games played:      24
Wins / Losses / Draws:  14 / 8 / 2
Total ETB won:     320 ETB
Total ETB spent:   175 ETB
Lottery tickets:   12 bought  |  1 won
XCoins earned:     145 🪙

━━━━━━━━━━━━━
🏅 Badges: 3   |   🔥 Streak: 6 days
```

```
[ 💳 Edit Telebirr ]
[ 🏦 Edit CBE account ]
[ 📊 Full history ]
[ 🏅 My badges ]
[ 🔙 Main menu ]
```

---

### 5.2 Edit Telebirr Number

```
💳 Edit Telebirr number
Current: 09XXXXXXXX

Enter new number:
```
→ Validate → confirm → save.

---

### 5.3 Edit CBE Account

```
🏦 Edit CBE Account
Current: 100XXXXXXXXXX

Enter new 13-digit CBE account number:
```
→ Validate → confirm → save.

---

### 5.4 Full Transaction History (Paginated — 10/page)

```
📊 History — Page 1 of 4

Mar 16, 2:32 PM – XO win vs User #[id]         → +9 ETB (cash) ✅
Mar 16, 1:15 PM – Lottery 10 ETB entry          → -10 ETB
Mar 15, 6:00 PM – Lottery win 🎉                → +85 ETB (cash, paid) ✅
Mar 15, 3:44 PM – XO loss vs @opp***            → -5 ETB | +0.5 ETB cashback
Mar 15,10:00 AM – Deposit 50 ETB (TxID:TXXXXX)  → ✅ verified
Mar 14, 8:22 PM – Referral bonus                → +5 🪙 XCoin
...
```
```
[ ← Previous ]   [ Next → ]
[ 🔙 Profile ]
```

---

### 5.5 Badges Screen

```
🏅 Your Badges

🥇 First Win          – Won your first game
🎟 Lottery Rookie     – First lottery ticket
🔥 7-Day Warrior      – 7-day streak ×2
👑 Premium Hunter     – Won Premium Jackpot
🏆 Top Referrer       – Top 3 referrer, March 2026
🔒 8 more to unlock...
```
```
[ 🔙 Profile ]
```

---

## 6. Wallet, Deposit & Withdraw Flows

### 6.1 Wallet Main Screen

```
💰 Wallet

ETB balance:        45.00 ETB
XCoin balance:      145 🪙
Pending payout:     85 ETB ⏳  (within 24h)

Total deposited:    275 ETB
Total won:          320 ETB (all time)

━━━━━━━━━━━
Last 5 deposits:
• Mar 16, 2:10 PM – 50 ETB (Telebirr) ✅
• Mar 14,11:05 AM – 25 ETB (CBE) ✅
• Mar 12, 9:30 AM – 100 ETB (Telebirr) ✅
• Mar 10, 4:15 PM – 50 ETB (Telebirr) ✅
• Mar 08, 7:00 PM – 50 ETB (CBE) ✅
```
```
[ ➕ Deposit ]
[ 🔄 Re-deposit 50 ETB ]
[ 📤 Withdraw ]
[ 🔙 Main menu ]
```

> **Re-deposit** shows the last deposited amount as a shortcut. If no prior deposit, this button is hidden.

---

### 6.2 Deposit Flow

**Step 1 — Choose method:**
```
➕ Deposit Funds
Minimum: 5 ETB

Choose payment method:
```
```
[ 💳 Telebirr ]
[ 🏦 CBE (Commercial Bank of Ethiopia) ]
[ ❌ Cancel ]
```

**Step 2A — Telebirr instructions:**
```
💳 Deposit via Telebirr

Send any amount (min 5 ETB) to:

📲  09XX XXX XXX
Name: xbirr Platform

After sending:
1. Open Telebirr → Transaction history
2. Copy TxID (starts with TELE...)
3. Tap "I paid" below

⚠️ Only same-day payments accepted.
Verified by official Telebirr checker.

⚠️ This is entertainment. License pending.
```
```
[ ✅ I paid — enter TxID ]
[ ❓ How to find TxID ]
[ ❌ Cancel ]
```

**Step 2B — CBE instructions:**
```
🏦 Deposit via CBE

Transfer any amount (min 5 ETB) to:

🏦  100XXXXXXXXXX
Name: xbirr Platform

After transferring:
1. Check CBE SMS for transaction reference
2. Tap "I paid" below and enter the code

⚠️ Only same-day payments accepted.
Verified by official CBE checker.

⚠️ This is entertainment. License pending.
```
```
[ ✅ I paid — enter TxID ]
[ ❓ How to find TxID (CBE) ]
[ ❌ Cancel ]
```

**Step 3 — TxID Entry:** (Pattern 2.3 applies from here)

**Step 4A — Success:**
```
✅ Deposit verified!

Amount:  50 ETB
Method:  Telebirr
TxID:    TELE20260316XXXXX
Time:    Mar 16, 2:10 PM EAT

New balance: 95 ETB 🎉
```
```
[ 🎟 Join a Lottery ]
[ 🎲 Play a Game ]
[ 🏠 Main menu ]
```

**Step 4B — Failure:** (See Section 20.1)

---

### 6.3 Withdraw Flow

**Entry: Wallet → [ 📤 Withdraw ]**

**Prerequisite checks (silent, before showing screen):**

| Check | Fail Response |
|---|---|
| Balance < 10 ETB | "⚠️ Minimum withdrawal is 10 ETB. Your balance: [X] ETB." → Main menu |
| No Telebirr AND no CBE linked | Pattern 4.6 (link payout method first) |

**Main Withdraw screen (if checks pass):**
```
📤 Withdraw Funds

Available balance: 45 ETB
Minimum withdrawal: 10 ETB

Withdrawals are processed manually within 24 hours.
Funds sent to your linked account.

Linked methods:
• 💳 Telebirr: 09XXXXXXXX
• 🏦 CBE: 100XXXXXXXXXX

Enter amount to withdraw (10–45 ETB):
```
→ User types amount.

**Validation:**
- Amount < 10 ETB: "⚠️ Minimum withdrawal is 10 ETB."
- Amount > balance: "⚠️ You only have [X] ETB. Enter [X] or less."
- Non-numeric input: "⚠️ Please enter a number (e.g. 25)."

**Confirmation screen:**
```
📤 Confirm Withdrawal

Amount:  30 ETB
Send to: Telebirr 09XXXXXXXX
         (or CBE if that's default)

Processing: within 24 hours
Proof will be posted at @xbirrproof.

Once submitted, this cannot be cancelled.
Remaining balance after: 15 ETB
```
```
[ 💳 Send to Telebirr ]
[ 🏦 Send to CBE ]
[ ❌ Cancel ]
```

**After confirmation:**
```
✅ Withdrawal request submitted!

Amount: 30 ETB
Method: Telebirr 09XXXXXXXX
Reference: WD-20260316-0091

Admin will process within 24 hours.
You'll get a notification when sent.
Check @xbirrproof for proof.

Remaining balance: 15 ETB
```
```
[ 🏠 Main menu ]
```

**Admin receives:** a withdrawal request entry in their pending payouts panel (Section 18.3) with user's `user_id`, display name, amount, and linked account.

---

## 7. Lottery Flow

### 7.1 Lottery Lobby

```
🎟 xbirr Lottery
ሎተሪ

Active pools:

🟢 5 ETB Pool    │ 18 players │ Pot: 81 ETB    │ Closes 6:00 PM
🟢 10 ETB Pool   │ 11 players │ Pot: 99 ETB    │ Closes 9:20 PM
🟢 25 ETB Pool   │  5 players │ Pot: 112 ETB   │ Closes 10:55 PM
⭐️ Premium       │  9 players │ Pot: see below │ Closes tomorrow 2:00 PM
```
```
[ Join 5 ETB Pool ]
[ Join 10 ETB Pool ]
[ Join 25 ETB Pool ]
[ ⭐️ Premium Jackpot ]
[ 🎫 My Tickets ]
[ 📜 Past Results ]
[ 📋 Rules ]
[ 🔙 Main menu ]
```

---

### 7.2 Join Lottery Pool — Entry

(Example: user taps "Join 10 ETB Pool")

```
🎟 10 ETB Lottery Pool

Pot now:      99 ETB
After you:    109 ETB
Your ticket:  #12 (if verified)
Draw time:    Today, 9:20 PM EAT

Prize:  ~98 ETB (90% of pot)
Fee:    ~11 ETB (10% platform)

Minimum 3 players required to draw.
Max 3 tickets per user per draw.
```
→ **PAYMENT GATE triggered** (Pattern 2.1) with entry fee = 10 ETB.

**After successful payment/balance deduction:**
```
🎟 You're in! Ticket #12
10 ETB Pool  │  Pot: 109 ETB  │  12 players
Draw: Today, 9:20 PM EAT

Good luck! 🍀
```
```
[ ➕ Add another ticket (+10 ETB) ]
[ 🎫 My tickets ]
[ 🔙 Lottery lobby ]
```

---

### 7.3 My Tickets

```
🎫 Active Tickets

10 ETB Pool (today 9:20 PM EAT)
  Ticket #12  │  Pot: 109 ETB  │  12 players

5 ETB Pool (today 6:00 PM EAT)
  Ticket #7   │  Pot: 81 ETB   │  18 players

Premium Jackpot (tomorrow 2:00 PM EAT)
  Ticket #4   │  See jackpot screen ⭐️
```
```
[ 🔙 Lottery lobby ]
```

---

### 7.4 Past Results

```
📜 Past Lottery Results

Mar 16, 6:00 PM – 5 ETB Pool
  Winner: Ticket #3 │ @gem***  │ 9 players │ Prize: 40 ETB ✅

Mar 16, 9:20 PM – 10 ETB Pool
  Winner: Ticket #7 │ User #[id]*** │ 11 players │ Prize: 89 ETB ✅

Mar 15,10:00 PM – 25 ETB Pool
  Winner: Ticket #2 │ @tad*** │ 10 players │ Prize: 225 ETB ✅

Mar 15, 2:00 PM – Premium Jackpot
  Winner: Ticket #4 │ @abi*** │ Prize: 1,100 ETB + Premium ⭐️ ✅

(See @xbirrproof for payment screenshots)
```
```
[ 🔙 Lottery lobby ]
```

---

### 7.5 Lottery Draw — Winner Message

```
🎉 አሸነፍህ/ሽ! You won!

10 ETB Lottery Pool
Ticket: #12 │ 12 players
Prize amount: 98 ETB
```
→ **PAYOUT CHOICE triggered** (Pattern 2.2).

---

### 7.6 Lottery Draw — Non-Winner Message

```
🎲 Result — 10 ETB Pool

Winner: Ticket #7 (12 players)
Prize: 98 ETB paid ✅

You: Ticket #12 — better luck next time!

Next 10 ETB draw is starting now.
```
```
[ 🔄 Join next draw ]
[ 🎟 All pools ]
[ 🔙 Main menu ]
```

---

### 7.7 Cancelled Draw (< 3 players)

```
⚠️ Draw cancelled — 10 ETB Pool

Not enough players joined (need 3 minimum).
Your entry has been refunded:
+10 ETB added back to your balance.

Sorry about that! Try the next draw.
```
```
[ 🔙 Lottery lobby ]
```

---

### 7.8 Lottery Rules

```
📋 Lottery Rules

1. Entry fee paid = 1 ticket. Max 3 tickets per pool per draw.
2. Draw runs at scheduled time or when admin triggers it.
3. Minimum 3 players required; draw cancelled + refunded if not met.
4. Prize = 90% of total pot. Platform keeps 10%.
5. Winner chosen randomly (timestamp-seeded draw).
6. Payout within 24h; proof on @xbirrproof.
7. No refunds after verified entry.
8. Entertainment only. License application pending.
```
```
[ 🔙 Lottery lobby ]
```

---

## 8. Premium Jackpot Flow

### 8.1 Prize Calculation Logic

```
Total pot         = number of entries × 100 ETB
Platform fee (10%)= total pot × 0.10
After fee         = total pot × 0.90
Telegram Premium  = 700 ETB (fixed, deducted from after-fee amount)
Cash prize        = after fee − 700 ETB
```

Example with 20 players (2,000 ETB pot):
- Platform fee: 200 ETB
- After fee: 1,800 ETB
- Telegram Premium deducted: 700 ETB
- **Cash prize: 1,100 ETB**

The displayed "prize" is always the dynamically calculated cash amount + "Telegram Premium ⭐️".
Draw can only be triggered when `cash prize > 0` (i.e., after-fee amount > 700 ETB, meaning pot > ~778 ETB, so minimum ~8 players before draw is sensible).

---

### 8.2 Premium Jackpot Lobby

```
⭐️ Premium Jackpot
ፕሪሚየም ጃክፖት

Pot:          1,680 ETB  (17 players × 100 ETB)
Platform fee: −168 ETB
After fee:    1,512 ETB
Premium gift: −700 ETB  ⭐️ (1 month Telegram Premium)
━━━━━━━━━━━━
Cash prize:   812 ETB 💵

+ 1 month Telegram Premium gifted to winner ⭐️

Closes: Tomorrow, 2:00 PM EAT
Players joined: 17
```
```
[ 🎟 Join – 100 ETB (1 ticket) ]
[ 🎟🎟 Double entry – 200 ETB (2 tickets) ]
[ 🎫 My entries ]
[ 🏆 Past winners ]
[ 📋 Rules ]
[ 🔙 Lottery lobby ]
```

---

### 8.3 Join Premium Jackpot

On "Join – 100 ETB":
```
⭐️ Join Premium Jackpot

Entry: 100 ETB
Pot after you: 1,780 ETB (18 players)
Updated cash prize: ~(1,780 × 0.9) − 700 = 902 ETB + Premium ⭐️

Draw: Tomorrow, 2:00 PM EAT
```
→ **PAYMENT GATE triggered** (Pattern 2.1) with 100 ETB.

**After verified:**
```
⭐️ You're in! Ticket #18
Pot: 1,780 ETB │ Cash prize: ~902 ETB + Premium ⭐️
Draw: Tomorrow, 2:00 PM EAT

Tell friends — bigger pot = bigger cash! 🔥
```
```
[ 👥 Invite friends ]
[ 🎫 My tickets ]
[ 🔙 Lottery lobby ]
```

---

### 8.4 Double Entry (200 ETB)

```
⭐️ Double Entry

2 tickets purchased = 2× chance to win!
Total fee: 200 ETB (1 transaction)

Pay 200 ETB in ONE transfer, then enter TxID.
```
→ **PAYMENT GATE triggered** with 200 ETB.
→ On success: 2 ticket numbers issued.

---

### 8.5 Premium Jackpot — Winner Message

```
🎊 አሸነፍህ/ሽ! Premium Jackpot Winner!

Ticket: #18 │ 18 players
━━━━━━━━━━━
💵 Cash: 902 ETB
⭐️ Telegram Premium: 1 month gifted to your account

Check Settings → Telegram Premium ✅
Proof posted at @xbirrproof
```
→ **PAYOUT CHOICE triggered** (Pattern 2.2) for the 902 ETB cash portion.
(Telegram Premium is always sent regardless of cash/XCoin choice.)

---

### 8.6 Premium Jackpot Rules

```
📋 Premium Jackpot Rules

Entry: 100 ETB / ticket │ Max 2 tickets per draw per user
Draw trigger: Admin decision (usually when cash prize > 500 ETB)
Prize: (Total pot × 90%) − 700 ETB as cash + 1 month Telegram Premium
Platform keeps 10% + absorbs Premium cost from fee income if pot too small.
Min 5 players before draw eligible.
Telegram Premium gifted manually; proof screenshot posted @xbirrproof.
```
```
[ 🔙 Jackpot lobby ]
```

---

## 9. Games Lobby

### 9.1 Games Lobby Screen

```
🎲 xbirr Games

Choose a game:
```
```
[ 🔴 XO (Tic-Tac-Toe)    – 5 ETB ]
[ ✂️ Rock-Paper-Scissors  – 5 ETB ]
[ 🔢 Number Guess (1–100) – 5 ETB ]
[ 🚧 More games soon...          ]
```
```
[ 🔙 Main menu ]
```

**Prize breakdown (same for all games unless noted):**
- Random match win: **9 ETB** (90% of 10 ETB pot)
- Friend invite win: **8 ETB cash OR 10 XCoins** (winner's choice)
- Draw: **4.50 ETB each** (90% split, rounded; or 5 XCoins each if XCoins chosen)
- Loss cashback: **+0.50 ETB** automatically added to balance

---

## 10. XO Game Flow (Random & Friend Invite)

### 10.1 XO Entry Screen

```
🔴 Tic-Tac-Toe (XO)

Entry fee: 5 ETB

Prize:
• Random match win:      9 ETB cash
• Friend invite win:     8 ETB cash OR 10 XCoins 🪙
• Draw (any mode):       4.50 ETB each (or 5 🪙)
• Loss cashback:         +0.50 ETB auto-credited

How do you want to play?
```
```
[ 👤 Random opponent ]
[ 🔗 Invite a friend ]
[ 🔙 Games lobby ]
```

---

### 10.2 Random Match — Payment & Queue

On "👤 Random opponent":
→ **PAYMENT GATE triggered** (Pattern 2.1) with 5 ETB.

**After payment verified / balance deducted:**
```
⏳ Finding opponent...

Game: XO  │  Your stake: 5 ETB
Queue: 1st in line

You'll be notified instantly when matched.
(Auto-cancel after 5 minutes if no match)
```
```
[ ❌ Leave queue & refund ]
```

**After 5 minutes without match:**
```
⏱ No opponent found.
Your 5 ETB has been refunded to your balance.

Want to try again or invite a friend?
```
```
[ 🔄 Try random again ]
[ 🔗 Invite a friend instead ]
[ 🔙 Games lobby ]
```

---

### 10.3 Friend Invite — Generate Link

On "🔗 Invite a friend":
→ **PAYMENT GATE triggered** (Pattern 2.1) with 5 ETB.

**After payment verified:**

Bot generates a **one-time game invite token** (e.g. `xo_[random8chars]`) tied to this user's `user_id` and stored as pending.

```
🔗 Game Invite Ready!

Share this link with one friend:
t.me/xbirrbot?start=game_[token]

• Link is valid for 30 minutes
• Only works for 1 person
• Friend must also pay 5 ETB to join
• Winner gets 8 ETB cash OR 10 XCoins 🪙

Waiting for your friend to join...
```
```
[ 📤 Share invite link ]
[ ❌ Cancel invite & refund ]
```

**"Share invite link" button:**
→ Opens Telegram's native share sheet using `tg://msg_url?url=[invite_url]&text=Let's play XO on xbirr! 5 ETB each — winner takes 8 ETB. Join here:` so the user can forward to any chat.

**Waiting screen (shown while friend hasn't joined):**
```
⌛ Waiting for your friend...
Link expires in: 28 minutes

Token: game_[token]
```
```
[ ❌ Cancel & refund ]
```

---

### 10.4 Friend Invite — Expired or Cancelled

**If link expires (30 min, no one joined):**
```
⏰ Invite link expired.
No one joined in time.
Your 5 ETB has been refunded.
```
```
[ 🔗 Generate new invite ]
[ 🔙 Games lobby ]
```

**If inviter cancels:**
→ Link invalidated. 5 ETB refunded. Any message if friend tries to use cancelled link: "⚠️ This game invite is no longer active."

---

### 10.5 Friend Accepts Invite (Deep Link via /start)

When friend taps the invite link, `/start` fires with `game_[token]` payload.

**If friend is not onboarded yet:** Complete onboarding first (Section 4), then token resolved.

**After onboarding (or if already a user), show:**
```
🎮 Game Invite

[Display Name of inviter] invited you to play XO!

Entry fee: 5 ETB
Prize (if you win): 8 ETB cash OR 10 XCoins 🪙

Ready to play?
```
```
[ ✅ Accept & pay 5 ETB ]
[ ❌ Decline ]
```
→ **PAYMENT GATE triggered** (Pattern 2.1) with 5 ETB.

**After friend pays:** Both players notified → game starts (10.6).

**If friend declines:**
→ Inviter notified: "❌ Your friend declined the game. Your 5 ETB refunded." → refund issued.

---

### 10.6 Game Board — Match Start

**Sent to both players:**
```
🎮 XO Match started!

[Display Name 1]  ❌  vs  ⭕  [Display Name 2]

❌ goes first — [Display Name of X player], your move!
```

**Board (inline keyboard, 3×3):**
```
[ · ] [ · ] [ · ]
[ · ] [ · ] [ · ]
[ · ] [ · ] [ · ]
```
Each button = position 1–9 internally. Empty = `·`, played X = `❌`, played O = `⭕`.

**Turn indicator (updated after each move):**
```
[Board state]

⏱ [Display Name]'s turn  │  60 seconds
```

**Opponent's turn message (for the waiting player):**
```
[Board state]

⏳ Waiting for [opponent display name]...
```

---

### 10.7 Win State

Message to winner:
```
🏆 You won! አሸነፍህ/ሽ!

[Final board]

[Display Name] wins!
```
→ **PAYOUT CHOICE triggered** (Pattern 2.2).
- Random match: prize = 9 ETB
- Friend invite: prize = 8 ETB cash OR 10 XCoins

Message to loser:
```
😔 [Display Name] won this round.

[Final board]

Cashback: +0.50 ETB added to your balance 🪙
```
```
[ 🔄 Play again ]
[ 🔙 Games lobby ]
```

---

### 10.8 Draw State

```
🤝 It's a draw!

[Full board — all 9 filled]

Draw payout: 4.50 ETB each (or 5 🪙 XCoins each)
```
→ **PAYOUT CHOICE triggered** (Pattern 2.2) for each player separately.

---

### 10.9 Timeout / Forfeit

**Player doesn't move within 60 seconds:**
To the timed-out player:
```
⏱ Time's up! You didn't move in time.
[Opponent display name] wins by forfeit.

Cashback: +0.50 ETB added 🪙
```

To the opponent:
```
🏆 [Timed-out player] ran out of time.
You win by forfeit!
```
→ **PAYOUT CHOICE triggered** for winner.

**Player blocks bot or goes offline mid-game:**
→ After 120 seconds of inactivity on their turn: same forfeit logic applies.

---

## 11. Rock-Paper-Scissors Flow

### 11.1 Entry

```
✂️ Rock-Paper-Scissors

Entry fee: 5 ETB

Prize:
• Win (random):         9 ETB cash
• Win (friend invite):  8 ETB cash OR 10 XCoins 🪙
• Draw:                 4.50 ETB each (or 5 🪙)
• Loss cashback:        +0.50 ETB auto

How to play:
• Both players pick simultaneously (30 sec)
• Neither sees the other's choice until both have picked
• If one player doesn't pick in 30s — forfeit (opponent wins)
```
```
[ 👤 Random opponent ]
[ 🔗 Invite a friend ]
[ 🔙 Games lobby ]
```
→ Same queue/invite flow as XO (Patterns in Section 10.2–10.5 apply identically). Replace board with move picker.

---

### 11.2 Move Selection Screen

Sent to both players simultaneously when match starts:
```
✂️ RPS Match vs [opponent display name]

Make your move — 30 seconds!
Neither of you can see each other's choice yet.
```
```
[ 🪨 Rock ]   [ 📄 Paper ]   [ ✂️ Scissors ]
```
→ After player picks, show:
```
✅ Your choice: 🪨 Rock
Waiting for [opponent]... (22 seconds left)
```
→ Once both pick (or timer runs out for one):

---

### 11.3 RPS Result Logic — All Outcomes

**Both pick within 30 seconds:**

| Your pick | Opponent pick | Result |
|---|---|---|
| Rock | Scissors | You win 🏆 |
| Scissors | Paper | You win 🏆 |
| Paper | Rock | You win 🏆 |
| Rock | Paper | You lose |
| Scissors | Rock | You lose |
| Paper | Scissors | You lose |
| Any | Same as yours | Draw |

**Win message:**
```
🪨 You played: Rock
✂️ [Opponent] played: Scissors

Rock crushes Scissors — You win! 🏆
```
→ PAYOUT CHOICE triggered.

**Loss message:**
```
🪨 You played: Rock
📄 [Opponent] played: Paper

Paper covers Rock — you lose.
Cashback: +0.50 ETB added 🪙
```

**Draw message:**
```
🪨 You both played: Rock

It's a draw! 🤝
Draw payout: 4.50 ETB each
```
→ PAYOUT CHOICE triggered for each.

**One player times out (30 sec, no pick):**
```
⏱ [Player] didn't pick in time.
[Opponent] wins by forfeit!
```
→ PAYOUT CHOICE triggered for winner. Loser gets +0.50 ETB cashback.

**Both players time out simultaneously:**
```
⏱ Both players ran out of time.
Game cancelled. Full refunds issued (5 ETB each).
```

---

## 12. Number Guess Flow

### 12.1 Entry

```
🔢 Number Guess (1–100)

Entry fee: 5 ETB

Rules:
• Both players guess a number 1–100 simultaneously
• Closest to the secret number wins
• Neither player sees the other's guess until revealed
• 60 seconds to guess

Prize:
• Win (random):         9 ETB cash
• Win (friend invite):  8 ETB cash OR 10 XCoins 🪙
• Draw:                 4.50 ETB each (or 5 🪙)
• Loss cashback:        +0.50 ETB auto
```
```
[ 👤 Random opponent ]
[ 🔗 Invite a friend ]
[ 🔙 Games lobby ]
```
→ Same queue/invite flow as XO (Sections 10.2–10.5 apply).

---

### 12.2 Guess Input Screen

Sent to both players simultaneously when match starts:
```
🔢 Number Guess vs [opponent display name]

Type a number between 1 and 100.
Closest to the secret number wins!
You have 60 seconds — opponent can't see your guess.
```
→ User types a number. Bot validates:
- Not a number: "⚠️ Please type a number between 1 and 100."
- Out of range: "⚠️ Must be between 1 and 100."
- Valid:
```
✅ Your guess: 47 — locked in.
Waiting for [opponent]...
```

---

### 12.3 Result Logic — All Outcomes

**Secret number generated:** random integer 1–100, revealed only at result time.

| Scenario | Outcome |
|---|---|
| Player A closer (different distances) | Player A wins |
| Player B closer (different distances) | Player B wins |
| Both equally close, different guesses | Draw (see below) |
| Both guess the exact same number | Draw |
| Both guess the exact secret number | Draw (rare but possible) |
| One player times out | Other player wins by forfeit (no secret number needed) |
| Both time out | Cancelled, full refunds |

**Win message:**
```
🔢 Results!

Secret number: 52
Your guess:     47  (difference: 5)  ← Closer!
[Opponent]:     61  (difference: 9)

You were closer — You win! 🏆
```
→ PAYOUT CHOICE triggered.

**Loss message:**
```
🔢 Results!

Secret number: 52
Your guess:     61  (difference: 9)
[Opponent]:     47  (difference: 5)  ← Closer

[Opponent] was closer — you lose.
Cashback: +0.50 ETB added 🪙
```

**Draw — equally close, different numbers:**
```
🔢 Results!

Secret number: 52
Your guess:     47  (difference: 5)
[Opponent]:     57  (difference: 5)

Equal distance — It's a draw! 🤝
Draw payout: 4.50 ETB each
```
→ PAYOUT CHOICE triggered for each.

**Draw — both same guess:**
```
🔢 Results!

Secret number: 52
You both guessed: 47

Same guess — It's a draw! 🤝
Draw payout: 4.50 ETB each
```
→ PAYOUT CHOICE triggered for each.

**Draw — both guess exact secret number:**
```
🔢 Results!

Secret number: 52
You both guessed: 52 — PERFECT! 🎯

It's an exact tie! Draw payout: 4.50 ETB each.
```
→ PAYOUT CHOICE triggered for each.

**Forfeit (one times out):**
```
⏱ [Player] didn't guess in time.
[Opponent] wins by forfeit!
```
→ PAYOUT CHOICE for winner. Cashback +0.50 ETB for forfeiter.

**Both time out:**
```
⏱ Both players didn't guess in time.
Game cancelled. Full refunds issued (5 ETB each).
```

---

## 13. Referral System

### 13.1 Design Principles
- **Referral code = referrer's `user_id`** (unique to every Telegram account, no separate code generation needed).
- **Referral link:** `t.me/xbirrbot?start=ref_[user_id]`
- **Reward triggers only after:** referred user's FIRST verified payment of ≥ 5 ETB (lottery entry or game). Joining without paying = "pending", no reward issued to either side.
- **Reward currency: XCoins**, not ETB. (Referral bonuses are in-bot, not cash.)
- Fraud protection: same `user_id` cannot refer themselves. Max 1 reward per referred user (no repeat rewards for the same person).

---

### 13.2 Referral Home Screen

**Entry: 👥 Invite Friends button**

```
👥 Refer & Earn
ጓደኞችህን ጋብዘው XCoins አግኝ! 🪙

Your referral link:
t.me/xbirrbot?start=ref_[user_id]

Reward (in XCoins 🪙):
• Friend joins via your link
• Friend makes ≥5 ETB first payment
→ You: +5 🪙 XCoins
→ Friend: +5 🪙 XCoins — automatically!

Pending (not yet paid): don't count.

Your stats:
Total referred:    11
Successful (paid): 4   → +20 🪙 earned
Pending:           7   (waiting for first play)

This week's top referrer:
[Display Name] – 9 successful → +50 🪙 bonus!
```
```
[ 📋 Copy link ]
[ 📤 Share link ]
[ 📊 My referral list ]
[ 🏆 Referral leaderboard ]
[ 🔙 Main menu ]
```

**"Copy link" button:**
Uses Telegram's native `copy_text` parameter on `InlineKeyboardButton` — passes the referral URL as `copy_text`. When tapped, Telegram client copies it to clipboard instantly. **No bot callback needed; no second screen shown.**

**"Share link" button:**
Opens Telegram's native share sheet using:
`tg://msg_url?url=t.me/xbirrbot?start=ref_[user_id]&text=🎲 Join xbirr — Ethiopia's gaming bot! Win real birr. Get +5 XCoins free when you play your first entry! Join with my link:`
This opens a chat picker in-app — user selects any contact or group to forward the message.

---

### 13.3 My Referral List

```
📊 Your Referrals

1. [Display Name]  │ Joined Mar 16, 2:00 PM  │ ✅ Paid → +5 🪙
2. [Display Name]  │ Joined Mar 15,11:30 AM  │ ✅ Paid → +5 🪙
3. [Display Name]  │ Joined Mar 15, 9:00 AM  │ ⏳ Pending first play
4. [Display Name]  │ Joined Mar 14, 5:45 PM  │ ✅ Paid → +5 🪙
5. [Display Name]  │ Joined Mar 13, 7:10 PM  │ ⏳ Pending

Pending users: need to make ≥5 ETB payment to unlock reward.
```
```
[ 🔄 Refresh ]
[ 🔙 Referrals ]
```

---

### 13.4 Referral Fraud Prevention Notice

Shown once, the first time user taps "Share link":
```
⚠️ Fair play
Referral XCoins are for genuine unique users.
Same device / phone multiple accounts are filtered.
Abuse disqualifies all related accounts.
```
```
[ ✅ Understood ]
```

---

### 13.5 Referral Reward Notifications

**To referrer (when friend's first payment verified):**
```
🎉 Referral reward unlocked!

[Display Name of friend] just made their first 5 ETB+ entry.

Reward:
• You: +5 🪙 XCoins
• [Friend]: +5 🪙 XCoins

Your total XCoins: [updated balance] 🪙

[ 👥 Invite more ]   [ 🏠 Main menu ]
```

**To referred user (after their first payment verified):**
```
🎁 Welcome bonus!

Because you joined via [Display Name]'s link
and played your first entry — you both got +5 🪙 XCoins!

Your XCoin balance: [N] 🪙
Use them on lottery or games!

[ 🎟 Lottery ]   [ 🎲 Games ]   [ 🏠 Main menu ]
```

---

### 13.6 Weekly Top Referrer Bonus

Every Monday 9:00 AM EAT:
```
🏆 Weekly Top Referrer!

You ranked #1 with 9 successful referrals this week!
Bonus: +50 🪙 XCoins added!

Top 3:
1. [You]  – 9 referrals
2. [Name] – 6 referrals
3. [Name] – 4 referrals

New week starts now. Keep inviting! 💪
```
```
[ 📤 Share my link ]   [ 🏠 Main menu ]
```

---

## 14. Leaderboard & Streaks

### 14.1 Leaderboard & Streaks Hub

```
🏆 xbirr Champions

Weekly Top 10 — ETB won + games played
━━━━━━━━━━━━━━━━━━━
1. [Display Name] – 2,340 ETB │ 48 games 👑
2. [Display Name] – 1,890 ETB │ 35 games
3. [Display Name] – 1,450 ETB │ 29 games
...
Your rank: 14th (320 ETB, 24 games)
━━━━━━━━━━━━━━━━━━━
🔥 Your streak: 5 days
Next milestone: Day 6 → +3 🪙 XCoins
```
```
[ 📅 Weekly board ]
[ 🗓 Monthly King/Queen ]
[ 🎯 My streak ]
[ 🎁 Claim daily bonus ]
[ 🔙 Main menu ]
```

---

### 14.2 Streak Details & Tiers

```
🔥 Your Daily Streak

Current: 5 days  │  Best ever: 11 days

Reward tiers (in XCoins 🪙):
• Days 1–3:   +1 🪙 per day
• Days 4–6:   +3 🪙 per day
• Day 7:      +5 🪙 + FREE 10 ETB lottery ticket 🎟
• Day 7+ :    +5 🪙/day, 7-day tickets stack weekly
• (Future)    Day 7 badge → spin reward unlocked 🎰

⚠️ Miss one day = streak resets to 0.
Active = opening the bot OR playing any game.
Midnight EAT resets the day counter.

Last active: Today ✅
```
```
[ 🎁 Claim today's bonus ]
[ 🔙 Leaderboard ]
```

---

### 14.3 Claim Daily Bonus

**If available:**
```
🔥 Streak bonus claimed!

Day 5 → +3 🪙 XCoins added
New XCoin balance: [N] 🪙

Come back tomorrow — Day 6 gives another +3 🪙!
Day 7: free lottery ticket waiting 🎟
```
```
[ 🎟 Use ticket ]   [ 🔙 Back ]
```

**If already claimed:**
```
✅ Already claimed today!
Come back tomorrow for Day 6 bonus (+3 🪙).
```

**Day 7 Special:**
```
🎉 7-DAY WARRIOR! ፈቃቅ ሆንህ!

Day 7 bonus:
• +5 🪙 XCoins
• FREE 10 ETB Lottery ticket added! 🎟
• Badge earned: 🔥 "7-Day Warrior"
• Spin reward unlocked (coming soon) 🎰
```
```
[ 🎫 View my tickets ]   [ 🏠 Main menu ]
```

---

### 14.4 Monthly Leaderboard

```
🗓 Monthly — March 2026

Prize pool:
🥇 1st: 300 ETB + "King/Queen" badge
🥈 2nd: 150 ETB
🥉 3rd: 75 ETB

Ranked by total ETB wagered volume

Current standings:
1. [Display Name] – 28,400 ETB volume
2. [Display Name] – 21,000 ETB
3. [Display Name] – 18,300 ETB
...
Your rank: 8th – 12,400 ETB

Resets Apr 1, 2026 at 12:00 AM EAT.
```
```
[ 📅 Weekly board ]   [ 🔙 Back ]
```

---

### 14.5 Monthly Reset Broadcast

Sent to all users on 1st of month, 9:00 AM EAT:
```
🗓 New month — New Champion!

March 2026 winner: [Display Name] 👑
Prize: 300 ETB + King badge paid ✅

April leaderboard starts NOW.
Play games & lotteries to climb!

[ 🏆 Leaderboard ]   [ 🎲 Play now ]
```

---

## 15. XCoin — In-Bot Currency

### 15.1 What XCoin Is

- **XCoin 🪙** is xbirr's in-bot reward currency.
- Cannot be withdrawn as real cash — spend in-bot only.
- Earned via: streak bonuses, referral rewards, choosing XCoin payout on game/lottery wins.
- Spent on: entering lottery pools, entering games (instead of ETB).
- Value: admin-configured conversion rate (default: 2 XCoins = 1 ETB of entry fee credit).
  - Example: 5 ETB game entry = 10 XCoins needed.
  - Example: 10 ETB lottery = 20 XCoins needed.
- Future use: spin wheel (7-day streak milestone), badge unlocks, special events.

### 15.2 XCoin Balance Display

- Shown on: `/start` return, wallet screen, profile screen, any win screen.
- Format: `145 🪙` (number + coin emoji).
- Full name "XCoin" used in help screens and descriptions.

### 15.3 Using XCoins in Payment Gate

When user has XCoins, the PAYMENT GATE (Pattern 2.1) includes an extra option:
```
[ 🪙 Pay with XCoins ([N] XCoins available) ]
```
Bot shows required XCoins for the action and confirms before deducting.

### 15.4 XCoin Earn Summary

| Source | Amount |
|---|---|
| Streak Day 1–3 | +1 🪙/day |
| Streak Day 4–6 | +3 🪙/day |
| Streak Day 7+ | +5 🪙/day |
| Referral (both sides) | +5 🪙 each |
| Weekly top referrer #1 | +50 🪙 |
| Weekly top referrer #2 | +30 🪙 |
| Weekly top referrer #3 | +20 🪙 |
| Win (choose XCoin payout) | Game/lottery prize × XCoin rate |
| Draw (choose XCoin payout) | Draw amount × XCoin rate |
| Future: spin reward | TBD |

---

## 16. Proof & Transparency Channel

### 16.1 Proof Channel Button

```
📸 Proof & Transparency

Every payout is posted publicly. No exceptions.
Channel: @xbirrproof

What's posted:
• Telebirr / CBE receipt screenshot per payout
• Lottery draw results (pot, players, winner ticket #)
• Premium Jackpot: cash transfer + Premium gift screenshot
• All names/numbers masked for privacy

Last 5 payouts:
• Mar 16, 2:32 PM – 9 ETB (XO win) to [***]
• Mar 16, 6:00 PM – 89 ETB (Lottery) to [***]
• Mar 15,10:00 PM – 225 ETB (Lottery) to [***]
• Mar 15, 2:00 PM – 902 ETB + Premium to [***]
• Mar 15, 9:45 AM – 9 ETB (RPS win) to [***]

Verified by official Telebirr & CBE checker.
```
```
[ 📢 Join @xbirrproof ]
[ 🔙 Main menu ]
```

---

### 16.2 Proof Channel Post Templates (Admin Posts These)

**Game payout:**
```
✅ Payout Sent
Game: [XO / RPS / Number Guess] │ 5 ETB match
Winner: [Display Name masked] (User #[last 4 of ID])
Prize: 9 ETB │ Telebirr / CBE
Time: Mar 16, 2:32 PM EAT
[Screenshot attached]
```

**Lottery payout:**
```
🎟 Lottery Payout
Pool: 10 ETB │ 12 players │ Pot: 109 ETB
Winner Ticket: #7
Prize: 98 ETB │ Telebirr
Time: Mar 16, 9:20 PM EAT
[Screenshot attached]
```

**Premium Jackpot payout:**
```
⭐️ Premium Jackpot Paid
Players: 18 │ Total pot: 1,780 ETB
Winner Ticket: #18
Cash: 902 ETB via CBE ✅
Telegram Premium: gifted to @[winner]'s account ✅
Time: Mar 17, 2:00 PM EAT
[2 screenshots: transfer + Premium activation]
```

**Withdrawal payout:**
```
📤 Withdrawal Processed
User: [masked] (Ref: WD-20260316-0091)
Amount: 30 ETB │ Telebirr
Time: Mar 16, 5:00 PM EAT
[Screenshot attached]
```

---

## 17. Support & Help Center

### 17.1 Help Center Main Screen

```
ℹ️ Help & Rules
```
```
[ 💳 How to deposit ]
[ 💸 How payouts work ]
[ 📤 How to withdraw ]
[ 🎟 Lottery rules ]
[ 🎮 Game rules ]
[ 🛡 Fair play policy ]
[ 📜 Terms & Rules ]
[ 📞 Contact admin ]
[ 🚨 Report a problem ]
[ 🔙 Main menu ]
```

---

### 17.2 How to Deposit

```
💳 Depositing Funds

1. Tap 💰 Wallet → ➕ Deposit
2. Choose Telebirr or CBE
3. Send minimum 5 ETB to our account (shown on screen)
4. Copy TxID from your receipt / SMS
5. Tap "I paid" and enter the TxID
6. Verified automatically in ~5–15 seconds!

Minimum: 5 ETB  │  No maximum
TxIDs from more than 24h ago are not accepted.
```
```
[ 💰 Go to Wallet ]   [ 🔙 Help ]
```

---

### 17.3 How Payouts Work

```
💸 How Payouts Work

After you win:
• Your prize shows as "Pending payout" in Wallet
• You choose: cash or XCoins (see Wallet screen)
• Cash: admin manually sends to your Telebirr or CBE
• Usually within 24h (large amounts up to 48h)
• Proof posted on @xbirrproof every time

Make sure Telebirr or CBE is linked in 👤 Profile!
If delayed beyond 48h → contact admin.
```
```
[ 📞 Contact admin ]   [ 📸 @xbirrproof ]   [ 🔙 Help ]
```

---

### 17.4 How to Withdraw

```
📤 How to Withdraw

1. Go to 💰 Wallet → 📤 Withdraw
2. Minimum: 10 ETB balance required
3. You must have Telebirr or CBE linked
4. Enter amount → confirm → request submitted
5. Admin processes within 24 hours
6. Proof posted on @xbirrproof

XCoins cannot be withdrawn as cash — spend in-bot only.
```
```
[ 💰 Go to Wallet ]   [ 🔙 Help ]
```

---

### 17.5 Contact Admin

```
📞 Contact xbirr Admin

Admin: @xbirrSupport
Usual response: within 12 hours

Before contacting, check:
• Payout timeline is up to 24h (48h for large)
• TxID must be exact — copy-paste it
• Check @xbirrproof for your payout proof

Type your message and we'll forward it to admin:
```
→ User types free text → forwarded to admin with:
`[Support message from User #[user_id] / @username / Name: [display name]]: [message text]`

```
[ ✅ Send ]   [ 🔙 Cancel ]
```

After send:
```
✅ Message sent!
Admin usually replies within 12 hours.
Reference: SUP-20260316-[N]
```

---

### 17.6 Report a Problem

```
🚨 Report a Problem

Describe what happened.
Include: ticket/game ID, TxID, amount, time.
```
→ Forwarded to admin with user context.

```
[ ✅ Submit ]   [ 🔙 Cancel ]
```

After submit:
```
✅ Report submitted.
Reference: RPT-20260316-[N]
Admin reviews within 24 hours.
```

---

## 18. Admin-Only Flows

> Hidden from all regular users. Access via `user_id` whitelist in bot config. Not discoverable by non-admin users.

### 18.1 Admin Entry

Command: `/admin` (works only for whitelisted `user_id`)

```
🔐 xbirr Admin Panel

Date: Mar 16, 2026 │ 2:32 PM EAT

Today at a glance:
Active users:       42
New signups:        7
Pending verifs:     3
Pending payouts:    2
Pending withdrawals:1
Open lotteries:     4
Game queues:        1 waiting (XO)
```
```
[ 💳 Verifications (3) ]
[ 💸 Payouts (2) ]
[ 📤 Withdrawals (1) ]
[ 🎟 Lotteries ]
[ 👥 Users ]
[ 📢 Broadcast ]
[ 📊 Analytics ]
[ 🔙 Exit ]
```

---

### 18.2 Pending Verifications

```
💳 Pending TxID Verifications (3)

1. User #[id] (@bereket) │ 10 ETB │ Telebirr │ T9X123 │ 2:15 PM
2. User #[id] (@tigist)  │ 100 ETB│ CBE      │ C8Y456 │ 1:50 PM
3. User #[id] (no @)     │ 5 ETB  │ Telebirr │ T7Z789 │ 1:20 PM
```
```
[ Review #1 ]   [ Review #2 ]   [ Review #3 ]
[ 🔙 Admin ]
```

Per-item review:
```
Review Deposit
User: #[id] – @bereket – Bereket Tadesse
TxID: T9X123  │  Method: Telebirr  │  Amount: 10 ETB
Submitted: 2:15 PM EAT
Auto-verify result: ✅ Match (amount + date + account)
```
```
[ ✅ Approve ]
[ ❌ Reject (enter reason) ]
[ ⚠️ Flag ]
[ 🔙 List ]
```

---

### 18.3 Pending Payouts & Withdrawals

```
💸 Pending Payouts

1. User #[id] @bereket │ 98 ETB  │ Lottery 10 ETB │ Telebirr 09XXX │ Mar 16
2. User #[id] @tigist  │ 9 ETB   │ XO win         │ CBE 100XXX     │ Mar 16

📤 Pending Withdrawals

3. User #[id] (Dawit)  │ 30 ETB  │ Ref: WD-0091   │ Telebirr 09XXX │ Mar 16
```
```
[ Mark #1 sent ]   [ Mark #2 sent ]   [ Mark #3 sent ]
[ 🔙 Admin ]
```

Mark as sent (per item):
```
Mark User #[id] @bereket 98 ETB as sent?
Confirm after completing the Telebirr transfer.
Bot will notify user + trigger @xbirrproof post.
```
```
[ ✅ Confirm sent ]   [ 🔙 Cancel ]
```

---

### 18.4 Lottery Management

```
🎟 Active Lotteries

• 5 ETB:    18 players │ Pot: 81 ETB    │ Closes 6:00 PM
• 10 ETB:   11 players │ Pot: 99 ETB    │ Closes 9:20 PM
• 25 ETB:    5 players │ Pot: 112 ETB   │ Closes 10:55 PM
• Premium:   9 players │ Pot: 1,680 ETB │ Closes tomorrow 2:00 PM
```
```
[ ▶ Force draw (5 ETB) ]    [ ▶ Force draw (10 ETB) ]
[ ▶ Force draw (25 ETB) ]   [ ▶ Force draw (Premium) ]
[ ➕ Open new pool ]
[ 🔙 Admin ]
```

Force draw confirmation shows player count, pot, calculated prize, and "Are you sure?" before running.

---

### 18.5 User Management

```
👥 User Search
Type @username, name, or user ID:
```
→ Admin types → result:
```
User: #[user_id]
Name: [display name]   │ @username (if set)
Telebirr: 09XXXXXXXX   │ CBE: 100XXXXXXXXXX
Balance: 45 ETB        │ XCoins: 145 🪙
Joined: Mar 10, 2026, 11:00 AM EAT
Games: 24 played       │ Referred by: #[referrer_id]
Status: ✅ Active
```
```
[ 🚫 Freeze ]
[ 💰 Manual credit/debit ETB ]
[ 🪙 Manual credit/debit XCoin ]
[ 📊 Full history ]
[ 📨 Message user ]
[ 🔙 Search ]
```

---

### 18.6 Broadcast

```
📢 Broadcast

Send to:
```
```
[ All users ]
[ Active (played this week) ]
[ Specific user ID ]
```
→ Admin picks audience → types message → preview shown → confirm.

---

### 18.7 Analytics

```
📊 Analytics — Last 7 Days

DAU:              42 avg/day
New users:        18
Deposits:         3,450 ETB
Payouts sent:     2,890 ETB
Platform revenue: 560 ETB (est.)

Top activity:
• XO games:         112 matches
• 10 ETB Lottery:   67 entries
• Premium Jackpot:  23 entries

Referrals:          14 paid / 31 joined
Avg. deposit→game:  8 minutes
Streak claims:      87 today
```
```
[ 📅 Last 30 days ]   [ 🔙 Admin ]
```

---

## 19. Notifications & Background Events

| Trigger | Recipient | Summary |
|---|---|---|
| Deposit verified | Depositor | Amount + new balance |
| Deposit failed | Depositor | Error + retry buttons |
| Game entry paid, queue joined | Player | Queue position + cancel option |
| Match found (games) | Both players | Game starts |
| Game invite accepted | Inviter | Game starts |
| Game invite declined | Inviter | Refund issued |
| Game invite expired | Inviter | Refund issued |
| Game win | Winner | Prize + PAYOUT CHOICE |
| Game loss | Loser | Result + cashback noted |
| Game draw | Both | Draw amount + PAYOUT CHOICE |
| Game forfeit (timeout) | Both | Win/loss by forfeit |
| Lottery entry confirmed | Buyer | Ticket # + draw time |
| 10 min before lottery closes | All pool participants | Reminder + current pot |
| Lottery win | Winner | PAYOUT CHOICE triggered |
| Lottery non-win | All others | Result + next draw prompt |
| Lottery draw cancelled (<3 players) | All participants | Refund notice |
| Payout sent (cash) | Winner/withdrawer | Confirmation + @xbirrproof link |
| Referral reward unlocked | Referrer + referred | +5 🪙 each |
| Weekly top referrer | Top 3 | Bonus XCoins credited |
| Daily streak available | All users (if not claimed by 8:00 PM EAT) | Reminder |
| Streak broken | Affected user | Reset to 0 notice |
| Day 7 streak hit | User | Free ticket + badge + spin teaser |
| Monthly leaderboard reset | All users | New month message |
| Admin message reply | User | Direct reply from admin |

---

## 20. Edge Cases & Error States

### 20.1 Payment / Deposit Errors

| Situation | Bot Response |
|---|---|
| TxID already used | "⚠️ This TxID was already deposited. Each TxID can only be used once. Contact support if this is a mistake." |
| Amount below 5 ETB | "⚠️ Minimum deposit is 5 ETB. Please send more and use the new TxID." |
| TxID not found / wrong account | "❌ This TxID couldn't be verified. Check: 1) You paid to our number 2) TxID is copied exactly 3) Payment was today." |
| Verifier service down | "⏳ Verification is temporarily unavailable. Please try again in a few minutes or contact admin." |
| Duplicate entry same lottery pool | "⚠️ You already have [N] ticket(s) in this pool. Maximum is 3 per draw." |
| Insufficient balance, XCoins, no linked payout | Payment Gate shows correct options only. No invalid paths shown. |

### 20.2 Game Flow Errors

| Situation | Bot Response |
|---|---|
| Try to join queue already in queue | "⚠️ You're already waiting for an opponent! [Cancel queue] to leave." |
| Try to join game without payout method | Warning + option to link method or continue with XCoins only. |
| Game board message deleted | Bot re-sends board with note: "Here's your current board:" |
| Opponent blocks bot mid-game | After 120s inactivity on their turn: forfeit. Winner notified. |
| Invalid board tap (already played square) | "⚠️ That square is taken. Pick another." — no state change. |
| Both timeout same moment | "⏱ Both players timed out. Game cancelled. Full refunds issued." |

### 20.3 Referral / Invite Errors

| Situation | Bot Response |
|---|---|
| User tries to use own referral link | "⚠️ You can't refer yourself. Share with a friend!" |
| Expired game invite link | "⚠️ This game invite has expired. Ask [name] to send a new one." |
| Already-used game invite link (1-time only) | "⚠️ This invite has already been used." |
| Referral for already-registered user | "⚠️ This user is already registered on xbirr." (No reward.) |

### 20.4 No Username Edge Cases

- If user has no Telegram `@username`: always use First+Last name or `User #[user_id]`.
- In public channel posts: mask display as `Geme***` (first 4 chars + `***`) or `User #[last4 of id]`.
- In admin panel: always show full `user_id` regardless of username presence.
- In game matchmaking announcements: use the resolved display name (never "null" or "None").

### 20.5 Withdraw Blocked States

| Situation | Bot Response |
|---|---|
| Balance < 10 ETB | "⚠️ Minimum withdrawal is 10 ETB. Your balance: [X] ETB." → wallet screen |
| No payout method linked | Pattern 4.6 shown. |
| Pending payout already queued | "⏳ You already have a pending payout of [X] ETB. Wait for it to be processed before requesting another." |

### 20.6 General Fallback Error

```
⚠️ Something went wrong.
Please try again. If it persists, contact @xbirrSupport.
Reference: ERR-[timestamp]
```
```
[ 🔁 Try again ]   [ 📞 Support ]   [ 🏠 Main menu ]
```

### 20.7 Anti-Fraud Flags (Auto-triggers for review)

- Same TxID submitted by 2+ different `user_id`s.
- More than 3 lottery entries per pool per draw from one `user_id`.
- Multiple `user_id`s sharing same phone number (Telebirr).
- Unusually fast TxID submissions (< 10 seconds after payment screen shown).
- `user_id` matching its own referral code parameter.

**Account freeze message:**
```
🚫 Your account has been temporarily paused.
Reason: Unusual activity detected for review.
Contact @xbirrSupport — we'll review within 24h.
If this is a mistake, we apologize.
```

---

## 21. Legal & Trust Layer

### 21.1 Payment Disclaimer (on every payment confirmation screen, below buttons)

```
⚠️ Entertainment only. Participation is voluntary (18+ only).
National Lottery License application in progress.
Terms: tap [ 📜 Rules ] in Help.
```

### 21.2 Terms Screen

```
📜 xbirr Terms & Rules

1. Users must be 18+ and Ethiopian residents.
2. Payments via Telebirr/CBE are final after verification.
3. Cash prizes paid within 24h (up to 48h for large amounts).
4. Bot owner may cancel/delay draws; cancelled draws refunded in full.
5. Disputes resolved by admin — decision final.
6. No cash refunds after verified game/lottery entry.
7. Abuse or fraud = permanent ban.
8. Operates under personal license; national lottery registration in progress.
9. We store only: Telegram user_id, phone number (last 4 visible to you only), and account numbers for payout.
10. XCoins have no cash value and cannot be withdrawn.

Full document (Amharic + English): [Google Doc link]
```
```
[ 🔙 Help ]
```

### 21.3 Privacy Rules

- Public posts: usernames/names always masked (first 3–4 chars + `***`).
- Full phone numbers never publicly visible — only last 4 digits in admin panel.
- `user_id` is used internally only — not exposed in any user-facing message.
- TxIDs stored per user for fraud checks only; not shared.
- CBE/Telebirr account numbers stored solely for payout routing.

---

## 22. Core UX Principles

### 22.1 Navigation
1. Inline keyboards for all flows; ReplyKeyboard as persistent home base.
2. Every screen has `[ 🔙 Back ]` or `[ 🏠 Main menu ]` — zero dead ends.
3. `/cancel` aborts any flow instantly from any depth.
4. After every major completed action → show main menu.

### 22.2 Identity
1. `user_id` is always the primary key — never `@username` alone.
2. Display name resolved by Section 2.4 rule everywhere — no "null" ever shown.

### 22.3 Payment
1. Payment Gate (Pattern 2.1) is the single implementation for all entry fees — no duplication.
2. Never ask for payment on bot start or menu navigation. Only ask when user actively tries to play/join.
3. Always show balance first — let user use existing balance before offering Telebirr/CBE.
4. Show TxID format example + "How to find TxID" help button on every payment screen.

### 22.4 Wins & Payouts
1. Payout Choice (Pattern 2.2) is shown after every win — never auto-assigned.
2. Cash payout requires linked payout method; XCoins never require linking.
3. Every cash payout marked as pending → admin sends → proof posted → user notified.

### 22.5 Time
1. All times shown as 12hr AM/PM EAT (e.g., "9:20 PM EAT", "2:00 AM EAT").
2. Midnight EAT used for streak reset and leaderboard day boundary.

### 22.6 Trust
1. @xbirrproof linked after every payout reference.
2. "Verified by official Telebirr/CBE checker" on every deposit screen.
3. Winner ticket numbers shown in past results.
4. Admin reachable from every support screen.

### 22.7 DRY/KISS
1. Payment Gate — one pattern, used everywhere entry fees appear.
2. Payout Choice — one pattern, used after every win.
3. TxID Entry & Verification — one pattern, no custom per-game logic.
4. User Display Name — one resolution rule applied everywhere.
5. Back/Cancel Rule — universally applied, never hardcoded per screen.
6. XCoin earn/spend logic — single conversion rate, single balance field.

---

## 23. MVP Phased Rollout (Week 1–4)

### Week 1 — Core Foundation

Goal: Working deposit → play → payout cycle with friends/family.

1. `/start` + onboarding (language, payout method linking, carousel)
2. Profile (view, edit Telebirr, edit CBE)
3. Wallet: deposit flow (Telebirr + CBE TxID verification)
4. Wallet: withdraw flow (manual, min 10 ETB, payout method required)
5. Single lottery pool (10 ETB only) — full flow + draw
6. Admin panel: verifications, payouts, withdrawals, force draw
7. @xbirrproof channel (manual admin posts for now)
8. Help + contact admin screen
9. PAYOUT CHOICE pattern on all wins (cash or XCoin)
10. Basic XCoin balance display (no earning yet, just show 0)

**Hard gate:** Do not open wider until full cycle (deposit → verify → play → win → payout → proof) is tested end-to-end at least 5 times manually.

---

### Week 2 — Games + Full Lottery + XCoin Earning

1. XO game: random queue + friend invite deep link flow
2. Rock-Paper-Scissors game (full result logic, Section 11)
3. Number Guess game (full tie-break logic, Section 12)
4. Cashback on losses (all games)
5. All lottery tiers: 5 / 10 / 25 ETB + Premium Jackpot
6. Daily streak + claim bonus (XCoins)
7. Referral system (link = `user_id`; reward after first 5 ETB payment)
8. Payment Gate pattern fully centralized (single implementation)
9. Profile badges (basic set: first win, lottery rookie, 7-day warrior)

---

### Week 3 — Engagement Layer + Trust Boost

1. Leaderboard (weekly + monthly)
2. @xbirrproof auto-post script (bot posts text after admin marks sent; admin uploads screenshot)
3. 10-min lottery close reminder notification
4. Anti-fraud: duplicate TxID check, max entries per pool enforcement, self-referral block
5. Broadcast tool (all users / active users)
6. Full Amharic translation pass for all key screens
7. Analytics dashboard in admin
8. Monthly leaderboard reset broadcast
9. Referral leaderboard + weekly top-3 XCoin bonus

---

### Week 4 — Polish & Pre-Scale

1. Badge gallery (full set + unlock notifications)
2. XCoin spin wheel placeholder (visible but locked — "7-day warrior unlock — coming soon")
3. Stars / TON payment placeholder buttons (inactive, shown grayed in deposit screen)
4. Terms & Rules Google Doc (Amharic + English) linked from help
5. Load/stress testing with 50+ concurrent users
6. "Export history" placeholder (marked coming soon)
7. Full Amharic version review pass
8. All edge cases (Section 20) tested and confirmed handled

---

**End of @xbirrbot PSD v2.0**

*Document covers: 23 sections │ 90+ screens/flows │ 50+ edge cases │ 4-week phased rollout*
*Key changes from v1.0: user_id as primary key • XCoin in-bot currency • unified Payment Gate + Payout Choice patterns • friend invite XO deep link • full RPS + Number Guess tie logic • Premium Jackpot correct prize formula • working withdraw flow (min 10 ETB) • referral code = user_id • Telegram-native copy_text + share URL • combined payout method onboarding • 12hr AM/PM EAT times • winner ticket # in results • no-username fallback*
*Next revision: Telegram Stars + TON payment flow, Spin Wheel mechanic, Amharic full translation spec*
*Owner: Gemechis │ Bot: @xbirrbot │ Proof: @xbirrproof │ Announce: @xbirrannounce*
