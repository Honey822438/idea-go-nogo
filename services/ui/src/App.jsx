import React, { useState } from "react";
import { session } from "./api.js";
import { Discover, Login, Profile, Validate } from "./components/Forms.jsx";
import History from "./components/History.jsx";

const PAGES = { Profile, Discover, Validate, History };

export default function App() {
  const [loggedIn, setLoggedIn] = useState(Boolean(session.token));
  const [page, setPage] = useState("Validate");
  const Page = PAGES[page];

  return (
    <main>
      <h1>Idea Go / No-Go</h1>
      {!loggedIn ? (
        <Login onDone={(isNew) => { setPage(isNew ? "Profile" : "Validate"); setLoggedIn(true); }} />
      ) : (
        <>
          <nav>
            {Object.keys(PAGES).map((name) => (
              <button key={name} aria-current={page === name} onClick={() => setPage(name)}>
                {name}
              </button>
            ))}
            <button onClick={() => { session.token = null; setLoggedIn(false); }}>Log out</button>
          </nav>
          <Page />
        </>
      )}
    </main>
  );
}
