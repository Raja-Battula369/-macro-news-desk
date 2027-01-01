MACRO NEWS DESK
This site does not use Claude. A script collects the data.

A) JUST LOOK AT IT
Open index.html. It shows the data saved in data.js.

B) RUN IT ON YOUR COMPUTER WITH FRESH DATA
1. Install Python from python.org. On Windows, tick "Add python.exe to PATH".
2. Windows: double-click START-windows.bat.
   Mac: open Terminal, type  python3  and a space, drag run.py into the window and press Enter.
3. The page opens after about one minute. Keep the black window open and the data refreshes every 30 minutes.

C) PUT IT ONLINE FREE WITH GITHUB (refreshes itself, your computer can be off)
1. Make a free account at github.com with your own email.
2. Press + then New repository. Name it macro-news-desk, choose Public, press Create repository.
3. Press "uploading an existing file". Drag in all the files from this folder except refresh.yml. Press Commit changes.
4. Open Settings, then Pages. Under Source choose GitHub Actions.
5. Go back to Code. Press Add file, Create new file. In the name box type exactly:
      .github/workflows/refresh.yml
   Open refresh.yml from this folder in Notepad, copy everything, paste it there and press Commit changes.
6. Open the Actions tab. When the run turns green, your site is at
      https://YOUR-NAME.github.io/macro-news-desk/
The data refreshes about every 30 minutes on weekdays. GitHub can start runs late when it is busy.
Everyone who has the link can see the site. Do not put passwords or private files in the repository.

Netlify Drop or similar: you can drag index.html and data.js there, but the data will not refresh by itself.

UPDATE BY HAND SOMETIMES (base.json)
Rates of central banks other than the Fed and ECB, gold buying and bank targets have no free automatic source here.
They show the date they were checked. Edit base.json to change them.

Past reactions are odds, not certainties. This is not financial advice.
