# Senior Computer Basics — Curriculum

Nov 12, 2026 · @Yo

The app teaches 56 short lessons in six parts. Everyone takes Part 1, which includes the STOP safety rule; Parts 2–4 follow a set order; Parts 5–6 appear only when the computer or the helper calls for them.

## How every lesson works

Every lesson takes 3–5 minutes, shows one idea per screen, and reads each screen aloud. Back and Next sit in the same place on every screen. \[Helper\] stands for the name, photo and phone number entered in helper setup.

| Part of a lesson | What it holds |
| --- | --- |
| Steps | 3–7 screens, each one picture plus 1–3 short sentences |
| Try it | The hands-on part: on the real computer, in the practice area, or by looking at a picture |
| Check | One question with big answer buttons; a wrong answer shows the right one kindly and moves on |
| STOP card | The STOP card, always spelled out, only in lessons that have a risky moment |
| Done | "Well done" and what comes next; progress saves automatically |

**The safety rule is STOP, and it is always spelled out.** Wherever STOP appears (the rule card, the home screen, every reminder and the printed card), its four steps appear with it:

> **Weird or scary? STOP.**
>
> **S — Stop.** Don't click, call back or reply.
>
> **T — Tell \[Helper\],** on the number you already have, never one from the message.
>
> **O — Only after \[Helper\] checks** do you log in, pay, or send mail or email.
>
> **P — Patience.** Nothing real is too urgent.

Every card ends the same way: **Call \[Helper\] first: \[phone number\].** In every safety check, "Not sure — ask \[Helper\]" counts as a correct answer.

There is one rule, not a choice of rules: one rule taught the same way everywhere is easier to remember. Each safety lesson tags the step it practises, and the app names it in full, for example "That's the T in STOP: Tell \[Helper\], on the number you already have."

**Lesson tags used below**

- **Start here / When needed / Oops:** when the lesson appears.
- **Real / Practice area / Picture:** where the Try it happens. Real means on the actual computer, only where that is harmless. Practice area means a fake inbox, browser or pop-up inside the app.
- **Shows if:** the hardware, Windows version or helper choice that makes the lesson appear.
- **Rule:** the lesson ends with the STOP card, applied to its scenario.
- **Win 10/11:** steps or pictures that differ between versions.

## Recommended order

Parts 1–4 run as one 32-lesson path, with safety lessons spread between the basics so the safety rule keeps coming back.

1. **Part 1, all eight lessons** (1.1–1.8). Lesson 1.2, the STOP safety rule, cannot be skipped.
2. **4.1 Fake virus warnings**, early, because it is the most common scare.
3. **2.1–2.5**: Start menu, windows, switching, seeing and hearing.
4. **4.3 Phone scams and fake family voices.**
5. **2.6–2.9**: files, flash drives, printing, handy keys.
6. **3.1–3.3**: browser, Back and tabs, logging in safely.
7. **4.2, 4.4, 4.5**: scam emails, remote access, codes and passwords.
8. **3.4–3.5**: email and video calls.
9. **4.6–4.10**: payment scams, updates, shopping, online friends, what to do if scammed.

If the helper marks the person as already using email and the internet, the app moves 4.1–4.5 to straight after Part 1. Finished safety lessons come back as one-question refreshers when the app opens. Parts 5 and 6 sit outside the path; they appear under "When you need it" and inside the "Something looks wrong" button.

## What the app detects

The app reads these once at startup and again when hardware changes. Every check is read-only, so the app never changes a setting, and the helper can override any show or hide.

| Check | How the app finds out | What it changes |
| --- | --- | --- |
| Windows 10 or 11 | OS build number; 22000 or higher is Windows 11 | Pictures and steps in every lesson tagged Win 10/11 |
| Laptop or desktop | `GetSystemPowerStatus`; battery flag 128 means no battery | Shows 5.10; adds the lid step to 1.7 |
| Mouse or touchpad | Asked in helper setup, since laptops often have both | Wording and pictures in 1.3 and 1.4 |
| Number of screens | `Screen.AllScreens` or `EnumDisplayMonitors` | Puts 5.9 near the top of "When you need it" |
| Flash drive in or out | `WM_DEVICECHANGE` arrival and removal; `DriveInfo` type Removable | Live reactions in 2.7 and 5.7 |
| Printer installed | `PrinterSettings.InstalledPrinters`, ignoring Print to PDF, XPS, OneNote and Fax | Shows 2.8 and 6.8 |
| Wi-Fi and Bluetooth | `Windows.Devices.Radios` | Shows 5.11 and 5.12 |
| Camera | `DeviceInformation` with the VideoCapture class | Shows 3.5 and 5.13 |
| Keyboard layouts | Current and installed input languages | Where the @ key is in 1.5; Win+Space step in 6.2 only if 2+ layouts |
| Default browser | `UserChoice` ProgId for https links in the registry | Edge, Chrome or Firefox pictures in Part 3 |

## Part 1 — First steps

Everyone takes these eight lessons in order, about 39 minutes in all.

### 1.1 Welcome: how this app works

*Start here · Picture · 3 min*

1. "This app teaches you to use your computer, one small step at a time."
2. "I read every screen out loud. Press the speaker button to hear it again."
3. Point to Back and Next: "They are always in the same place."
4. "You can't break the computer by clicking. There is always a way back."
5. "Stop whenever you like. Next time, the app opens right where you left off."
6. &#91;Helper\]'s photo and name: "\[Helper\] set this up for you and is happy to help."

**Check:** "Can clicking break your computer?" → No.

### 1.2 Your safety rule: STOP

*Start here · Required · Practice area · Rule · 6 min*

1. "Sometimes a warning, an email or a phone call tries to scare you or rush you."
2. "Scammers want you to act fast and keep it secret. That is how they win."
3. "Your safety rule is STOP: Stop, Tell \[Helper\], Only after \[Helper\] checks, Patience. Each letter is one step."
4. "S is for Stop. Don't click, call back or reply."
5. "T is for Tell \[Helper\], on the number you already have, never one from the message."
6. "O is for Only after \[Helper\] checks do you log in, pay, or send mail or email."
7. "P is for Patience. Nothing real is too urgent. Real problems can wait a day."
8. "If anyone tells you not to tell your family, it is a scam. Every time."

**Try it:** Three short scenes: a red warning with a phone number, an email saying "your account is locked", and a caller saying "Grandma, I'm in trouble, don't tell Mom." Each time, press **Stop, then tell \[Helper\]**.

**Check:** "A message says: act now or lose your money. What do you do?" → Stop, then tell \[Helper\].

**Note:** The STOP card is shown spelled out wherever it appears. The helper prints it for the edge of the screen during setup.

### 1.3 Pointing and clicking

*Start here · Practice area · 5 min*

1. Picture of the mouse or touchpad: "This moves the arrow on the screen."
2. "Rest your hand on the mouse and slide it gently. Watch the arrow move." Touchpad: slide one finger.
3. "To click, press the left button once and let go." Touchpad: tap once.
4. "Keep the mouse still while you click."

**Try it:** Balloons float slowly across the screen; click each one. No time limit, and the balloons stay large if clicks miss.

**Check:** "Which button do you press to click?" → The left one.

**Note:** Mouse or touchpad wording comes from helper setup. If the arrow is hard to see, the lesson links to 2.4.

### 1.4 Double-click, right-click, scroll and drag

*Start here · Practice area · 6 min*

1. Double-click: "Two quick clicks. This opens things in folders and on the desktop."
2. Easier way: "Click once, then press Enter. That opens things too."
3. Right-click: "Press the right button once. A small menu appears. Press Esc to close it."
4. Scroll: "Roll the wheel to move a page up and down." Touchpad: slide two fingers.
5. Drag: "Press and hold the left button, move, then let go."

**Try it:** Open a gift box by double-clicking, right-click a photo to see its menu, scroll down a page to find a cat at the bottom, then drag three photos into an album.

**Check:** "How do you open a folder?" → Double-click it, or click once and press Enter.

**Note:** If double-clicking is hard, \[Helper\] can slow it down in Windows mouse settings (Additional mouse settings → Double-click speed).

### 1.5 Keyboard essentials

*Start here · Practice area · 6 min · Keyboard layout*

1. Letters and the Space bar.
2. Shift: "Hold it for one capital letter." Caps Lock: "Everything in capitals until you press it again. A light shows when it is on."
3. Backspace erases to the left; Delete erases to the right.
4. Enter: "Like saying OK. It finishes or sends."
5. The @ key, shown for the keyboard this computer uses.
6. Ctrl+Z: "Made a mistake? Hold Ctrl and press Z to undo it."
7. The Windows key: "It opens the Start menu. You'll use it next."

**Try it:** Type your first name, fix a planted typo with Backspace, type rose@example.com, then delete a word and bring it back with Ctrl+Z.

**Check:** "Everything you type is in CAPITALS. Which key fixes it?" → Caps Lock.

### 1.6 Turning on and signing in

*Start here · Picture, optional Real · Rule · 4 min*

1. Picture of the power button on a laptop and on a desktop: "Press it once and let go."
2. "The screen shows a picture and the time. This is the lock screen."
3. "Click, or press any key, to see where you sign in."
4. "Type your PIN or password and press Enter. A PIN is a short number code for this computer only."
5. "If it says wrong, check the Caps Lock light. On a keyboard with a number pad, check Num Lock is on."
6. "Your PIN is like your house key. Never tell it to anyone who calls or emails you."

**Try it (only if the helper allows it in setup):** Press Windows+L to lock the computer, then sign back in.

**Check:** "Your PIN doesn't work. What do you check first?" → The Caps Lock and Num Lock lights.

**Rule:** "Someone asks for your PIN or password? Stop. Call \[Helper\]."

### 1.7 Shutting down, restarting and sleep

*Start here · Real · 5 min · Win 10/11 · Laptop step*

1. "Click Start, then the power symbol. You'll see three choices."
2. Shut down: "Turns everything off. Use it at night or when you go away."
3. Restart: "Off and on again. Restarting fixes most problems, so try it first."
4. Sleep: "A nap. Press a key or the power button to wake it." Laptops: "Closing the lid usually puts it to sleep."
5. "If it says Working on updates, leave it alone. It can take a while, and that is normal."
6. Last resort: "If the computer is completely frozen, hold the power button for about 10 seconds until the screen goes dark."

**Try it:** A real shutdown. "Turn it back on and open this app. We'll carry on from here." The app saves its place first.

**Check:** "Something isn't working right. What do you try first?" → Restart.

**Win 10/11:** The power symbol is in the lower-left of Start on Windows 10 and the lower-right on Windows 11.

### 1.8 Locking, signing out and switching users

*Start here · Real · 4 min · Win 10/11*

1. "Stepping away for a moment? Lock the computer: hold the Windows key and press L."
2. "Locking keeps everything open. Your PIN brings you straight back."
3. "Signing out closes your apps and goes back to the sign-in screen. Save your work first."
4. "To sign out, click Start, then your name or picture, then Sign out."
5. "Ctrl, Alt and Delete together also show Lock, Switch user and Sign out. Press Esc to go back."
6. "If others use this computer, each person signs in to their own account."
7. "Back soon? Lock it. Done for the day? Shut down."

**Try it (only if the helper allows it in setup):** Press Windows+L, then sign back in.

**Check:** "You're making a cup of tea and coming straight back. What do you do?" → Lock it with Windows+L.

**Win 10/11:** Your name is at the bottom-left of Start on Windows 11; your picture is on the left edge of Start on Windows 10.

## Part 2 — Everyday Windows

Nine lessons, about 47 minutes, covering what people do every day. Lesson 2.8 shows only if a real printer is installed.

### 2.1 The Start menu: finding your apps

*Start here · Real · 4 min · Win 10/11*

1. "This is the Start button, the Windows symbol at the bottom of the screen."
2. "Click it, or press the Windows key. Your apps appear."
3. "The easiest way to find any app: start typing its name, then press Enter."
4. "Use an app a lot? Right-click it and choose Pin to taskbar. It will always be at the bottom."
5. "To close the Start menu, press Esc."

**Try it:** Open Calculator by pressing the Windows key and typing "calc", then close it with the X.

**Check:** "What is the fastest way to open an app?" → Press the Windows key and type its name.

**Win 10/11:** Start is at the bottom-left on Windows 10 and bottom-centre on Windows 11. Typing to search works the same on both.

### 2.2 Window buttons: minimize, maximize, close

*Start here · Real · 4 min*

1. "Every app opens in a window. The top-right corner has three buttons."
2. Minimize (–): "Hides the window in the taskbar. It is not closed. Click its picture at the bottom to bring it back."
3. Maximize (□): "Fills the whole screen. Click it again to make it smaller."
4. Close (X): "Closes the app. If you weren't finished, it usually asks whether to save."
5. "To move a window, drag the bar along its top."

**Try it:** The app opens a separate practice window with real Windows buttons. Minimize it, bring it back from the taskbar, maximize it, then close it.

**Check:** "You minimized a window. Where did it go?" → Down to the taskbar.

### 2.3 Switching between windows

*Start here · Real · 4 min*

1. "The taskbar shows every app you have open."
2. "Click a picture there to bring that window to the front."
3. "If an app has several windows, small previews appear. Click the one you want."
4. Optional: "Hold Alt and press Tab to step through your windows, then let go."

**Try it:** The app opens a red and a blue practice window. Bring each to the front from the taskbar.

**Check:** "How do you get back to a window you can't see?" → Click its picture on the taskbar.

### 2.4 Making everything easier to see

*Start here · Real · 6 min · Win 10/11*

1. "Let's make the screen fit your eyes."
2. Text size: a button opens the Windows text size page. "Move the slider, then press Apply."
3. Everything bigger: a button opens Display settings. "Choose 125% or 150% under Scale."
4. Mouse pointer: a button opens the pointer page. "Pick a bigger or brighter pointer."
5. Magnifier: "Hold the Windows key and press + to zoom in. Windows key and Esc turns it off."
6. Brightness: "Click the icons next to the clock and move the sun slider." Desktop monitors: the buttons on the monitor.
7. Web pages only: "Ctrl and + makes it bigger, Ctrl and – smaller, Ctrl and 0 back to normal."

**Try it:** Change the text size with the button and watch this app's words grow. Turn Magnifier on, then off.

**Check:** "Words on a web page are too small. Which keys help?" → Ctrl and +.

**Note:** The buttons open `ms-settings:easeofaccess-display`, `ms-settings:display` and `ms-settings:easeofaccess-mousepointer`. The app shows where things are; the person makes the change.

### 2.5 Sound: volume, mute and headphones

*Start here · Real · 4 min · Win 10/11*

1. "The speaker symbol is next to the clock, at the bottom-right."
2. "Click it. Drag the slider right for louder, left for quieter."
3. "A speaker with an X means the sound is off. Click the speaker by the slider to turn it back on."
4. "Many keyboards have volume keys with speaker symbols."
5. "Plug in headphones and the sound usually moves to them. If not, choose them from the list."

**Try it:** The app plays a gentle tune. Make it louder, mute it, then turn it back on.

**Check:** "There's a speaker with an X by the clock. What does it mean?" → The sound is off.

**Win 10/11:** Windows 11 lists outputs behind the arrow next to the slider; Windows 10 shows the device name above the slider.

### 2.6 File Explorer: where your things live

*Start here · Real · 6 min · Win 10/11*

1. "File Explorer is the yellow folder at the bottom of the screen. Windows key and E opens it too."
2. "Folders are like drawers. Documents holds letters, Pictures holds photos, Downloads holds things from the internet."
3. "Click a folder on the left to look inside. Double-click a file to open it."
4. "The back arrow at the top-left goes back one folder."
5. "Downloaded something and can't find it? Look in Downloads first."
6. "To see photos bigger, choose View, then Large icons."

**Try it:** The app places "Practice photo - sunflower" in Pictures. Find it and open it.

**Check:** "You downloaded a recipe. Where do you look?" → Downloads.

**Win 10/11:** View is a menu at the top on Windows 11 and a ribbon tab on Windows 10. If OneDrive is on, folders show small cloud symbols; that is normal.

### 2.7 Flash drives: open, copy, eject

*Start here · Real · Rule · 7 min · Detects flash drive*

1. "A flash drive holds files you can carry. It fits one way; if it won't go in, turn it over."
2. "Plug it in now." The app answers: "I see your flash drive!"
3. "Open File Explorer and click This PC. Your flash drive is there, called something like USB Drive."
4. "To copy a photo onto it, drag the photo onto the flash drive. The original stays where it was."
5. "Wait until the copying box closes."
6. "Right-click the flash drive and choose Eject. When Windows says it is safe, pull it out."
7. "Only use flash drives you know. One you found, or one that came in the mail, can carry a virus."

**Try it:** Copy the sunflower photo onto the flash drive, then eject it. The app confirms when it is removed.

**Check:** "What do you do before pulling out a flash drive?" → Eject it.

**Rule:** "A flash drive arrived that you didn't ask for? Don't plug it in. Call \[Helper\]."

### 2.8 Printing

*Start here · Real · Rule · 6 min · Shows if a printer is installed*

1. "Check the printer is on and has paper."
2. "In most apps, hold Ctrl and press P. Or look for Print in the File menu or the … menu."
3. "Check the printer's name and look at the small preview picture."
4. "Choose how many copies. To print one page, choose the pages option and type its number."
5. "Press Print."
6. "Nothing came out? The lesson 'The printer says offline' can help."
7. "Never search the internet for a printer help phone number. Scammers put fake ones there."

**Try it:** Print the one-page STOP card to keep beside the computer.

**Check:** "You only want page 2. What do you do?" → Choose pages and type 2.

**Rule:** "Printer trouble? Ask \[Helper\], not a phone number from the internet."

### 2.9 Handy keyboard keys

*Start here · Practice area · 6 min · Keyboard layout*

1. "Esc means never mind. It closes menus and cancels."
2. "Tab jumps to the next box in a form. Shift and Tab goes back."
3. "The arrow keys move the cursor, or move up and down a list or page."
4. "Page Up and Page Down move a screen at a time. Home and End jump to the start or end."
5. "Ctrl and C copies. Ctrl and V pastes. Ctrl and Z undoes."
6. "Ctrl and P prints. Ctrl and S saves."
7. "Alt and F4 closes the window you're in. With nothing open, it offers to shut down; press Esc if you don't want that."

**Try it:** A practice form. Tab between the Name, Town and Favourite colour boxes, copy the name into another box with Ctrl+C and Ctrl+V, undo with Ctrl+Z, and close a practice menu with Esc.

**Check:** "A menu opened by mistake. Which key closes it?" → Esc.

## Part 3 — Internet and email

Five lessons, about 30 minutes. Four of the five end with the STOP card. Pictures match the person's browser and the email service chosen in helper setup.

### 3.1 The web browser: address bar and search box

*Start here · Practice area · Rule · 6 min · Default browser*

1. "A web browser is the app that shows websites. Yours is this one." Shows the browser's icon.
2. "The long box at the top is the address bar. It shows where you are."
3. "If you know the address, type it there, like wikipedia.org, and press Enter."
4. "If you don't know it, type a few words to search, like weather tomorrow."
5. "Results marked Sponsored or Ad are paid adverts. Skip them and choose one below."
6. "Scammers buy adverts that look like real companies. For your bank, use the bookmark \[Helper\] made."

**Try it:** In the practice browser, search for library opening hours and skip the Sponsored result. Then type an address straight into the address bar.

**Check:** "You searched for your bank and the top result says Sponsored. What do you do?" → Skip it and use your bookmark.

**Rule:** "A website says to call a number or download something to fix a problem? Stop. Call \[Helper\]."

### 3.2 Back, tabs and closing pages

*Start here · Practice area · 5 min*

1. "The Back arrow at the top-left takes you to the page before."
2. "Tabs sit along the top like folder tabs. Click one to see that page."
3. "The small X on a tab closes just that page."
4. "Some links open a new tab. If Back doesn't work, look for another tab at the top."
5. "Click the star in the address bar to save a page you use often."
6. "The X at the very top-right closes the whole browser."

**Try it:** In the practice browser, open a link in a new tab, switch between tabs, close one, then go back.

**Check:** "Back doesn't take you back. What do you look for?" → Another tab at the top.

### 3.3 Logging in safely

*Start here · Practice area · Rule · 6 min*

1. "Logging in means typing your email and password to get into your account."
2. "Only log in on a site you opened yourself, from a bookmark or by typing the address."
3. "Never log in from a link in an email or text, even if it looks real."
4. "Check the address. mybank.example is not mybank-secure-login.example."
5. "A padlock does not mean a site is honest. Scam sites have them too."
6. "Letting the browser save passwords on your own home computer is fine. It won't fill them in on a fake site."
7. "On a library or shared computer, log out when you finish."

**Try it:** A practice email says "Your account will be closed. Log in here." The link opens a look-alike login page. Choose **Don't log in, use my bookmark** or **Ask \[Helper\]**.

**Check:** "An email says log in now or lose your account. What do you do?" → Don't use the link. Stop and call \[Helper\].

**Rule:** The full card.

### 3.4 Email: reading, replying and attachments

*Start here · Practice area · Rule · 7 min*

1. "Your inbox lists emails, newest at the top. Bold ones are unread."
2. "Click an email to read it."
3. "Reply answers the person who wrote. Reply all answers everyone on it, so use it carefully."
4. "New email starts a fresh one: who it's to, a short subject, your message, then Send."
5. "A paper clip means a file is attached. Open attachments only when you expected them."
6. "Check who it is really from: the email address, not just the name."
7. "Not sure an email is real? Don't reply and don't click. Show \[Helper\]."

**Try it:** In the practice inbox, read a message from \[Helper\], reply "Thank you!", open a photo \[Helper\] said was coming, then write a new email to \[Helper\].

**Check:** "An email you didn't expect has an attachment. What do you do?" → Don't open it. Ask \[Helper\].

**Rule:** The full card.

### 3.5 Video calls

*Start here · Real camera check · Rule · 6 min · Shows if a camera is found*

1. "A video call lets you see and talk to family through the camera."
2. "Use the app \[Helper\] set up. Someone sends you a link or calls you in that app."
3. "Before you join, check the camera and microphone buttons. A line through one means it is off."
4. "Look at the camera dot, not the screen, so people see your eyes."
5. "To leave, press the red button."
6. "A stranger wants a video call, or a company asks you to share your screen? Hang up. Call \[Helper\]."

**Try it:** The app turns on the camera so the person sees themselves. Nothing is sent anywhere. Find the small light next to the camera.

**Check:** "What does the red button do?" → Leaves the call.

**Rule:** "Asked to share your screen? Stop. Call \[Helper\]."

## Part 4 — Stay safe

Ten lessons, about 62 minutes. All of them end with the STOP card, and "Not sure — ask \[Helper\]" is always a correct answer in their checks.

### 4.1 Fake virus warnings

*Start here · Practice area · Rule · 7 min*

1. "Sometimes a web page pretends to be a warning: Your computer has a virus. Call this number now."
2. "It may be loud, flash red, fill the whole screen, or use the Microsoft or Windows name."
3. "Microsoft never puts a phone number in a warning. A phone number means it is a scam."
4. "It is only a web page. Your computer is fine."
5. "To close it, hold Alt and press F4. If nothing works, hold the power button until the computer turns off. That is safe."
6. "When you open the browser again and it offers to restore pages, say no."
7. "Then call \[Helper\] and say what happened."

**Try it:** After a "This is practice" screen, a full-screen fake warning appears inside the app with a quiet alarm. Close it with Alt+F4. Pressing "Call this number" gently explains why not and starts again.

**Check:** "A warning says call Microsoft at this number. What is it?" → A scam.

**Note:** In practice mode only, the app catches Alt+F4 so it closes the fake warning, not the app.

### 4.2 Scam emails and texts

*Start here · Practice area · Rule · 8 min*

1. "Scam emails and texts pretend to be your bank, a delivery company, a shop or the government."
2. "Warning signs: a rush, a threat, a prize, or a request to log in, pay or confirm your details."
3. "Look at the sender's address. A strange address is a warning sign."
4. "Texts about a missed parcel or an unpaid toll or fine, with a link, are very often scams."
5. "Never click the link. If you're worried, open the real website yourself or call the number on your card or bill."
6. "Delete it, or show \[Helper\]."

**Try it:** A practice inbox with eight emails and texts. Sort each into **Safe**, **Scam** or **Not sure — ask \[Helper\]**, with a short reason shown after each choice.

**Check:** "A text says your parcel is waiting. Pay a small fee at this link." → Scam. Don't click.

### 4.3 Phone scams and fake family voices

*Start here · Practice area · Rule · 7 min*

1. "Scammers phone too. They say they are your bank, the police, the government or tech support."
2. "Or a grandchild in trouble: I've been arrested, I need money, don't tell Mom."
3. "Computers can now copy a voice. A call can sound exactly like family and still be fake."
4. "Caller ID can be faked too. A call showing your bank's name can still be a scammer."
5. "Hang up, then call back on the number you already have."
6. "Agree on a family code word with \[Helper\], in person. Real family will know it."
7. "Your bank will never ask for your PIN, a code, or to move money to a safe account."

**Try it:** Listen to a recorded practice call: "Grandma, it's me…". Choose between **Hang up and call back**, **Ask for the code word** and **Send money**.

**Check:** "A caller who sounds like family says: don't tell anyone. What do you do?" → Hang up and call back on the number you already have.

**Note:** The code word is never typed into the app.

### 4.4 Never let anyone into your computer

*Start here · Picture · Rule · 5 min*

1. "Some programs let a person control your computer from far away."
2. "Scammers ask you to install one, such as AnyDesk, TeamViewer, Quick Assist or a support tool."
3. "Once they're in, they can see your bank and move your money."
4. "Real companies don't phone you to fix your computer. Microsoft never does."
5. "Only \[Helper\] connects to your computer, and only when you called \[Helper\] first."
6. "If a stranger is already connected, turn the computer off with the power button. Then call \[Helper\] and your bank."

**Try it:** Three pictures: a remote-access download page, a request to read out a connection code, and a permission box. For each, press **Stop**.

**Check:** "A caller asks you to type a code so they can help. What do you do?" → Hang up. Call \[Helper\].

### 4.5 Codes, passwords and PINs

*Start here · Practice area · Rule · 7 min*

1. "A password is a key. Use a different one for each important account."
2. "A good password is three or four unrelated words you can remember, joined together."
3. "Writing passwords in a notebook kept privately at home is fine. Don't keep it in your wallet."
4. "Sometimes a website texts you a code to prove it's you. That code is for typing in, never for saying."
5. "No real company, bank or family member will ask you to read a code to them. Anyone who asks is a scammer."

**Try it:** Build a practice password from word tiles; it is never saved. Then a practice text arrives with a code, followed by a "bank" call asking for it. Choose **Hang up**.

**Check:** "Someone calls asking for the code that was just texted to you." → Never share it. Hang up.

**Note:** The app never asks for or stores a real password.

### 4.6 Gift cards, wire transfers, crypto machines and cash by mail

*Start here · Picture · Rule · 6 min*

1. "Some payments can't be taken back. Scammers love them."
2. "Gift cards are for gifts. Anyone who asks you to pay with gift cards is a scammer, every time."
3. "The same goes for wire transfers, cryptocurrency or Bitcoin machines, and payment apps to strangers."
4. "No real business or government asks you to mail cash or hand it to a courier."
5. "If they want to stay on the phone while you go to the shop, that is a huge warning sign."
6. "If a cashier or bank teller asks what the money is for, tell them the truth. They are trying to help."

**Try it:** Six payment requests in pictures. Sort each into **Scam**, **OK** or **Ask \[Helper\]**.

**Check:** "A caller says pay your bill with gift cards. What is it?" → Always a scam.

### 4.7 Real and fake updates and warnings

*Start here · Picture · Rule · 6 min · Win 10/11*

1. "Windows updates itself. Real updates come from Settings, never from a web page or email."
2. Pictures of the real thing: the Windows Update page in Settings, and "Working on updates" during a restart.
3. "Fake: a web page saying Windows or your browser is out of date and to download something."
4. "Real protection lives in Windows Security, the shield symbol. Green ticks mean all is well."
5. "You don't need to buy antivirus from a pop-up. Windows already includes protection."
6. "Unsure if something is real? Close it, then open Settings yourself to check."

**Try it:** Pairs of pictures, one real and one fake update screen. Pick the real one.

**Check:** "A website says Update now, download here." → Fake. Close it.

**Win 10/11:** On Windows 10, add a helper note: support ended on October 14, 2025, and the one-year consumer extended updates ended on October 13, 2026, so \[Helper\] should look at upgrading.

### 4.8 Shopping safely and fake websites

*Start here · Practice area · Rule · 6 min*

1. "Shop at stores you know. Type their address or use a bookmark."
2. "A price far too good to be true, like a new TV for a tenth of the usual price, is a warning sign."
3. "Check the address carefully. A real shop's name with extra words or odd spellings is a fake."
4. "Pay by credit card online. It is easier to get money back than with a bank transfer."
5. "A pop-up saying you won a prize or a free gift card is a trick."

**Try it:** The practice browser shows three shops. Find the fake one: a look-alike address, a too-good price, and bank transfer as the only way to pay.

**Check:** "A site sells a new laptop for a tenth of the price and only takes bank transfers." → Scam.

### 4.9 Online friends who ask for money

*Start here · Picture · Rule · 5 min*

1. "Some scammers make friends online over weeks or months, on social media, email or dating sites."
2. "They often say they work overseas, on an oil rig or in the military."
3. "They never manage a video call, and always have a reason not to meet."
4. "Then comes an emergency: a hospital bill, a plane ticket, or an investment you can't miss."
5. "Someone you've never met in person asks for money or crypto? It is a scam. Stop and tell \[Helper\]."
6. "You won't be in trouble. These scammers fool smart, careful people."

**Try it:** A short chat story. Press **Stop** at the moment it turns into a scam.

**Check:** "An online friend you've never met needs money for a plane ticket." → Scam. Tell \[Helper\].

### 4.10 "I think I got scammed": what to do now

*Start here · Picture · Rule · 5 min · Also inside "Something looks wrong"*

1. "This happens to millions of careful people. You did nothing shameful, and acting fast helps."
2. "Stop paying and stop talking to them. Hang up or close it."
3. "Call your bank on the number on your card. Say what happened."
4. "Call \[Helper\]."
5. "With \[Helper\], change the password for any account you typed into a strange site."
6. "If someone connected to your computer, keep it off until \[Helper\] checks it."
7. "Report it to the fraud line shown here." The contact comes from the country picked in helper setup.
8. "Someone offers to get your money back for a fee? That is a second scam."

**Try it:** The steps become a checklist with big ticks, saved on this computer.

**Check:** "Someone calls offering to recover your lost money for a fee." → A scam.

**Note:** Keep reporting contacts in a per-country table, for example ReportFraud.ftc.gov in the US.

## Part 5 — When you need it

Fourteen lessons, about 67 minutes, outside the main path. Each shows only when the computer has the hardware or the helper turns it on, and the person picks them from one short list.

### 5.1 Two windows side by side

*When needed · Real · 4 min · Win 10/11*

1. "Drag a window by its top bar to the left edge of the screen. When an outline appears, let go."
2. "Windows offers your other windows for the right side. Click one."
3. "Holding the Windows key and pressing the left or right arrow does the same."

**Try it:** Put the two practice windows side by side.

**Check:** "How do you put two windows side by side?" → Drag one to the edge of the screen.

**Win 10/11:** Windows 11 also shows layouts when you rest the pointer on the maximize button.

### 5.2 A program stopped responding

*When needed · Real · 4 min · Win 10/11*

1. "Sometimes an app freezes and says Not Responding at the top."
2. "First, wait a minute. It often comes back."
3. "Still stuck? Hold Ctrl and Shift and press Esc. Task Manager opens."
4. "Click the frozen app, then End task."
5. "Still stuck? Restart the computer."

**Try it:** Open Task Manager with Ctrl+Shift+Esc, look at the list, then close it.

**Check:** "An app says Not Responding. What do you do first?" → Wait a minute.

**Win 10/11:** End task is at the top on Windows 11 and the bottom-right on Windows 10.

### 5.3 Copy, move, rename and new folders

*When needed · Real · 6 min · Win 10/11*

1. "Copy makes a second one. Right-click the file and choose Copy. Open the new folder, right-click an empty spot, and choose Paste."
2. "To move it instead, choose Cut, not Copy."
3. "To rename, right-click it, choose Rename, type the new name and press Enter."
4. "To make a folder, right-click an empty spot, choose New, then Folder. Type a name and press Enter."
5. "Made a mistake? Ctrl+Z undoes it."

**Try it:** Make a folder called Garden photos in Pictures, copy the sunflower photo into it, and rename the copy My sunflower.

**Check:** "Which keeps the original where it was, Copy or Cut?" → Copy.

**Win 10/11:** Windows 11 shows Cut, Copy, Rename and Delete as small symbols in a row at the top or bottom of the right-click menu.

### 5.4 Deleting and the Recycle Bin

*When needed · Real · 4 min*

1. "To delete a file, click it once and press Delete."
2. "It goes to the Recycle Bin, the wastebasket on the desktop. It isn't gone yet."
3. "To get it back, open the Recycle Bin, right-click the file and choose Restore."
4. "Emptying the Recycle Bin removes things for good. If you're unsure, ask \[Helper\] first."
5. "Files deleted from a flash drive skip the Recycle Bin and are gone straight away."

**Try it:** Delete the My sunflower copy, then restore it.

**Check:** "You deleted a photo by mistake. Where is it?" → In the Recycle Bin.

### 5.5 Finding a lost file

*When needed · Real · 4 min · Win 10/11*

1. "Look in Downloads first, then Documents and Pictures."
2. "In File Explorer, click the search box at the top-right and type part of the name."
3. "Files you used recently are listed on File Explorer's first page."
4. "In most apps, File then Open shows recent files too."

**Try it:** Find the My sunflower photo by searching for sunflower.

**Check:** "You can't find something you downloaded. Where do you look first?" → Downloads.

**Win 10/11:** The first page is called Home on Windows 11 and Quick access on Windows 10.

### 5.6 Photos from your phone

*When needed · Real · 7 min · Win 10/11*

1. "Connect the phone to the computer with its charging cable."
2. "Unlock the phone. On an iPhone, tap Trust or Allow. On Android, tap the USB message and choose File transfer."
3. "Open the Photos app on the computer and choose Import."
4. "Pick the photos you want, then Import. They go into Pictures."
5. "Wait until it finishes before unplugging the phone."

**Try it:** With a phone to hand, import one photo. Without one, follow the pictures.

**Check:** "The computer doesn't see your phone. What do you check?" → The phone is unlocked and you tapped Trust or File transfer.

### 5.7 Backing up photos to a flash drive

*When needed · Real · 6 min · Detects flash drive*

1. "Photos kept only on this computer are lost if it breaks. A copy on a flash drive keeps them safe."
2. "Plug in a flash drive you know." The app recognises it and checks there is enough space.
3. "Open Pictures. Select the folders you want, or press Ctrl+A for everything, then drag them onto the flash drive."
4. "Wait until the copying finishes. A big collection can take a while."
5. "Eject the flash drive and keep it somewhere safe, away from the computer."
6. "Do it again every few months, or after a trip with lots of photos."

**Try it:** Copy Pictures to the flash drive. If it is too small, the app says so before starting.

**Check:** "Why keep the flash drive away from the computer?" → So one accident can't lose both.

### 5.8 Opening a zip file

*When needed · Real · Rule · 3 min*

1. "A zip file is a bundle of files squeezed into one. Its picture is a folder with a zip."
2. "Right-click it and choose Extract All, then Extract."
3. "A normal folder appears with the files inside."
4. "Only open zip files you expected. Scammers hide viruses in them."

**Try it:** The app puts Practice bundle.zip in Downloads. Extract it.

**Check:** "An email you didn't expect has a zip file attached." → Don't open it. Ask \[Helper\].

### 5.9 Connecting a TV or second screen

*When needed · Real · 7 min · Detects screens*

1. "Connect an HDMI cable from the computer to the TV or monitor."
2. "On the TV remote, press Input or Source and pick the HDMI number your cable is plugged into."
3. "On the computer, hold the Windows key and press P."
4. "PC screen only shows just the computer. Duplicate shows the same picture on both. Extend makes one wide desk across both. Second screen only shows just the TV."
5. "To show photos or a video on the TV, Duplicate is easiest."
6. "The sound may move to the TV. Lesson 2.5 shows how to change it back."
7. "Before unplugging, press Windows+P and choose PC screen only."

**Try it:** Press Windows+P to see the four choices, then Esc. With a screen connected, try Duplicate, then PC screen only.

**Check:** "The TV says No signal. What do you press?" → Input or Source on the TV remote.

### 5.10 Laptop battery and charging

*When needed · Picture · 3 min · Shows if laptop*

1. "The battery symbol by the clock shows how full it is. A plug or lightning symbol means it is charging."
2. "Plug it in when Windows warns the battery is low."
3. "Leaving it plugged in at home is fine."
4. "Use the charger that came with it, or one \[Helper\] says is OK."
5. "Charge it before you take it out of the house."

**Check:** "The battery symbol shows a plug. What does that mean?" → It is charging.

### 5.11 Wi-Fi and Airplane mode

*When needed · Real · 5 min · Win 10/11 · Shows if Wi-Fi*

1. "Wi-Fi connects the computer to the internet without a cable. Its fan-shaped symbol is by the clock."
2. "Click it to see networks. Pick yours and type the password, often printed on the router."
3. "An airplane symbol means Airplane mode is on and the internet is off. Click it to turn it off."
4. "A cross or a globe over the Wi-Fi symbol means there is no internet."
5. "Free Wi-Fi in cafés is fine for reading news. Do your banking at home."

**Try it:** Open the Wi-Fi list, find your network, then close the list.

**Check:** "There's a small airplane by the clock. Why is there no internet?" → Airplane mode is on.

### 5.12 Bluetooth headphones and mice

*When needed · Real · 6 min · Win 10/11 · Shows if Bluetooth*

1. "Bluetooth connects things without a cable, like headphones or a mouse."
2. "Put the device in pairing mode. Usually you hold its power button until a light flashes."
3. "On the computer, the button here opens Bluetooth settings. Choose Add device, then Bluetooth."
4. "Click your device's name when it appears."
5. "Next time, it connects by itself when switched on."

**Try it:** Pair a real device if there is one; otherwise follow the pictures.

**Check:** "Your headphones don't appear in the list. What do you check?" → That they are in pairing mode, with the light flashing.

**Win 10/11:** The button opens `ms-settings:bluetooth`. Windows 10 labels it Add Bluetooth or other device.

### 5.13 Camera and microphone

*When needed · Real · Rule · 4 min · Shows if a camera is found*

1. "The camera is usually a small dot above the screen. A light beside it means it is on."
2. "A microphone symbol by the clock means an app is listening."
3. "Some laptops have a slider or key that covers the camera."
4. "Only turn the camera on for calls you started or expected."
5. "Settings shows which apps may use the camera and microphone."

**Try it:** Turn on the camera preview, find the light, then turn it off.

**Check:** "The camera light is on and you aren't on a call." → Close your apps and tell \[Helper\].

### 5.14 Taking a picture of the screen

*When needed · Real · 4 min*

1. "Want to show \[Helper\] something on your screen? Take a picture of it."
2. "Easiest: take a photo of the screen with your phone. It works even when a scam page fills the screen."
3. "Or hold the Windows key and press Print Screen. The screen dims for a moment."
4. "The picture is saved in Pictures, in the Screenshots folder."
5. "Send it only to \[Helper\], never to anyone who asked you for it."

**Try it:** Press Windows+Print Screen, then find the picture in Pictures → Screenshots.

**Check:** "A strange message fills your screen. What's the easiest way to show \[Helper\]?" → Take a photo of it with your phone.

**Note:** Some laptops need the Fn key held as well.

## Part 6 — Oops fixes

Ten quick fixes of 1–2 minutes each, about 20 minutes in all. They also appear as answers inside the "Something looks wrong" button, so the person can reach one in the middle of a problem. Each opens with "Nothing is broken" and has no check question, so the person can get back to what they were doing.

### 6.1 Everything got huge or tiny

*Oops · Real · 1 min*

1. "On a web page, hold Ctrl and press 0. The page goes back to its normal size."
2. "This happens when Ctrl is held down while the mouse wheel turns."
3. "Is everything on the screen huge? Magnifier may be on. Windows key and Esc turns it off."
4. "Still wrong? Lesson 2.4 resets the text size."

### 6.2 The keyboard types the wrong letters

*Oops · Real · 2 min · Keyboard layouts*

1. "Everything in capitals? Press Caps Lock once."
2. "The number keys on the right don't work? Press Num Lock once."
3. "Letters come out wrong, like Z instead of Y? The keyboard language changed. Hold the Windows key, press Space, and pick yours." Shown only when 2+ layouts are installed.

### 6.3 My PIN or password won't work

*Oops · Picture · Rule · 2 min*

1. "Check the Caps Lock light. Passwords care about capitals."
2. "Using the number keys on the right? Check Num Lock is on."
3. "Type slowly. Press the eye symbol to see what you typed."
4. "Still not working? Stop guessing, because too many tries can lock it for a while. Call \[Helper\]."

### 6.4 The screen went black after unplugging the TV

*Oops · Real · 2 min*

1. "Plug the TV cable back in. The picture shows on the TV again."
2. "Hold the Windows key and press P. Choose PC screen only."
3. "Now unplug the cable."
4. "No TV handy? Hold the power button until the computer turns off, then turn it on again."

### 6.5 The taskbar disappeared

*Oops · Real · 2 min · Win 10/11*

1. "Move the mouse to the very bottom of the screen. If the taskbar pops up, it is set to hide itself."
2. "A web page filling the whole screen? Press F11 or Esc."
3. "To keep the taskbar showing, right-click it, choose Taskbar settings, and turn off Automatically hide the taskbar."
4. "Still missing? Restart the computer."

### 6.6 A window is too big or off the edge

*Oops · Real · 1 min*

1. "Double-click the bar along the top of the window. It fills the screen neatly."
2. "Can't reach the top bar? Click inside the window, hold the Windows key and press the Up arrow."
3. "Still stuck? Close the app and open it again."

### 6.7 No sound

*Oops · Real · 2 min*

1. "Click the speaker by the clock. If it shows an X, click to turn the sound on, then move the slider up."
2. "Check where the sound is going: speakers, headphones or the TV. Pick the right one."
3. "Videos have their own volume button. Check that too."
4. "Check the speakers are switched on, or the headphones are plugged in all the way."
5. "Still nothing? Restart the computer."

### 6.8 The printer says "offline"

*Oops · Real · Rule · 2 min · Shows if a printer is installed*

1. "Turn the printer off, wait 30 seconds and turn it on again."
2. "Check the cable, or that the printer's Wi-Fi light is on."
3. "Restart the computer."
4. "Still offline? Call \[Helper\]. Never call a printer help number found by searching the internet."

### 6.9 No internet

*Oops · Real · Rule · 2 min*

1. "Look by the clock. An airplane symbol? Click it to turn Airplane mode off."
2. "A cross or globe on the Wi-Fi symbol? Click it and choose your network."
3. "Restart the router: unplug it, wait 30 seconds, plug it back in, then wait 2 minutes."
4. "Restart the computer."
5. "Still nothing? Call \[Helper\], or your internet company on the number printed on your bill."

### 6.10 The computer is frozen

*Oops · Picture · 2 min*

1. "Wait a minute or two. It may just be busy."
2. "If it says Working on updates, it isn't frozen. Leave it."
3. "Only one app stuck? Lesson 5.2 shows how to close it."
4. "Nothing moves at all? Hold the power button for about 10 seconds until it turns off. Wait a moment, then turn it on."
5. "If it freezes often, tell \[Helper\]."

## Check before final content

These details change between Windows builds, browsers or countries. Confirm each on real Windows 10 and 11 machines before recording lessons.

- [ ] **6.4:** With the screen black, does Windows+P, then the Up arrow three times, then Enter reliably reach PC screen only? If so, it replaces the power-off step.
- [ ] **6.4:** Does a laptop always return to its own screen after a restart with the TV unplugged?
- [ ] **5.3:** Do Cut, Copy, Rename and Delete show text labels in the Windows 11 right-click menu on current builds?
- [ ] **5.6:** Photos app Import steps on current Windows 10 and 11, and whether iPhone import needs Apple's Devices app.
- [ ] **5.6:** The wording of the Android USB choice (File transfer) on major phone brands.
- [ ] **5.14:** Where Windows+Print Screen saves when OneDrive backs up screenshots.
- [ ] **2.4, 5.12, 5.13:** Each `ms-settings:` link opens the intended page on both versions.
- [ ] **3.3:** Padlock wording stays true in Chrome, which shows a settings symbol instead of a padlock.
- [ ] **4.1:** The restore-pages prompt in Edge, Chrome and Firefox after a forced close.
- [ ] **4.1:** Catching Alt+F4 in the practice warning never traps the person in the app.
- [ ] **5.2:** Where End task sits in Task Manager on current builds.
- [ ] **6.3:** The eye symbol appears in both the PIN and password boxes.
- [ ] **1.5:** The @ key position for every keyboard layout offered.
- [ ] **4.7:** Windows 10 end-of-support and extended-update dates shown to helpers.
- [ ] **4.10:** Fraud-reporting contacts for every country offered in setup.
