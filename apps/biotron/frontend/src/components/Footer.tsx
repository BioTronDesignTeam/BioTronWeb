import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Mail, ArrowUp } from 'lucide-react';
import InstagramIcon from './InstagramIcon';
import { CONTACT, PROJECTS } from '../data/projects';
import { scrollToY } from '../lib/scroll';

export default function Footer() {
  const [year] = useState(() => new Date().getFullYear());
  return (
    <footer className="footer" id="contact">
      <div className="container-wide footer__inner">
        <div className="footer__brand">
          <span className="footer__word">BIOTRON</span>
          <p className="footer__tag">Solving biomedical problems with mechatronic solutions</p>
          <button className="footer__top" onClick={() => scrollToY(0)} aria-label="Back to top">
            <ArrowUp size={16} /> Back to top
          </button>
        </div>

        <nav className="footer__col" aria-label="Projects">
          <h2 className="footer__heading">Projects</h2>
          {PROJECTS.map((p) => (
            <Link key={p.slug} to={`/projects/${p.slug}`} className="footer__link">
              {p.name}
            </Link>
          ))}
          <Link to="/projects#past" className="footer__link">
            Past work
          </Link>
        </nav>

        <nav className="footer__col" aria-label="Team">
          <h2 className="footer__heading">Team</h2>
          <Link to="/sponsors" className="footer__link">
            Sponsors
          </Link>
          <Link to="/calendar" className="footer__link">
            Calendar
          </Link>
          <Link to="/join" className="footer__link">
            Join us
          </Link>
        </nav>

        <div className="footer__col">
          <h2 className="footer__heading">Contact</h2>
          <a href={`mailto:${CONTACT.email}`} className="footer__contact">
            <Mail size={16} /> {CONTACT.email}
          </a>
          <a href={CONTACT.instagram} target="_blank" rel="noreferrer" className="footer__contact">
            <InstagramIcon size={16} /> @uwaterloo_biotron
          </a>
        </div>
      </div>

      <div className="container-wide footer__base">
        <span>
          © {year} {CONTACT.org}
        </span>
        <span className="mono-label">Waterloo, ON · Canada</span>
      </div>
    </footer>
  );
}
