# HipnoToad

A picture with a separate soundtrack. Open films play as the picture. A song from a free library, or a Spotify playlist, plays over them. Winamp-style overlays and color effects sit on the clip.

## Run it

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Open the address Streamlit prints. Press **Start the vibe** on the picture. The first click has to happen on the picture so the browser will play sound.

## Host it on Streamlit

1. Push this folder to GitHub.
2. Deploy it at [share.streamlit.io](https://share.streamlit.io) with the main file `streamlit_app.py`.
3. Optional keys go in the app's Secrets. The names are listed in `.streamlit/secrets.toml.example`.
4. For Spotify login, add the app's address (with the trailing slash) as a redirect URI in the [Spotify dashboard](https://developer.spotify.com/dashboard), save the Client ID in Accounts, and press Sync Spotify.

A playlist link plays in the Spotify bar without that login. Random Spotify songs and full-track control need the connected app. Pexels, Pixabay, and Jamendo need their free keys before those sources will play.

Pictures come from Prelinger, the Internet Archive, NASA, the Library of Congress, and Wikimedia. Songs come from netlabels, the Great 78 Project, Audius, ccMixter, and Wikimedia.
