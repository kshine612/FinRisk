import { useEffect } from "react";
import { useLocation } from "react-router-dom";

import { SITE } from "../content";

/** Scrolls to #about or #contact when the address carries that hash. */
export function useHashScroll() {
  const { hash } = useLocation();
  useEffect(() => {
    if (!hash) return;
    document.getElementById(hash.slice(1))?.scrollIntoView?.({ block: "start" });
  }, [hash]);
}

export function SiteSections() {
  return (
    <>
      <section id="about" className="card about" aria-labelledby="about-title">
        <h2 id="about-title" className="section-title">
          About {SITE.name}
        </h2>
        <p>
          {SITE.name} helps people look at risk before they invest. It covers Indian and US stocks and gold in
          India and abroad, and turns price history into plain answers: how much an asset has swung, what its
          recent trend says, how a mix of assets would have held up, and what range of outcomes is plausible.
        </p>
        <p>
          It is built on three rules. Every number can be traced to a stated method. Nothing is presented as a
          guarantee. And what you see comes from sample data until you connect your own, so it is a tool for
          learning and testing ideas, not financial advice.
        </p>
        <p className="muted small">Designed and built by {SITE.builder}.</p>
      </section>

      <section id="contact" className="card contact" aria-labelledby="contact-title">
        <h2 id="contact-title" className="section-title">
          Contact
        </h2>
        <p>Questions, a bug, or an idea for a feature? Reach out through any of these.</p>
        <ul className="contact-list">
          <li>
            <a href={SITE.issuesUrl} target="_blank" rel="noopener noreferrer">
              Report an issue or suggest a feature
            </a>
          </li>
          <li>
            <a href={SITE.repoUrl} target="_blank" rel="noopener noreferrer">
              Project on GitHub
            </a>
          </li>
          <li>
            <a href={SITE.linkedinUrl} target="_blank" rel="noopener noreferrer">
              {SITE.builder} on LinkedIn
            </a>
          </li>
        </ul>
      </section>

      <footer className="site-footer muted small">
        <span>
          © {new Date().getFullYear()} {SITE.name}. Educational tool; not financial advice.
        </span>
      </footer>
    </>
  );
}
