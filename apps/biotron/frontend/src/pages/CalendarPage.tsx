import { ArrowUpRight, CalendarDays, CalendarPlus } from 'lucide-react';
import PageMeta from '../components/PageMeta';

const calendarID = (import.meta.env.VITE_GOOGLE_CALENDAR_ID || '').trim();
const source = encodeURIComponent(calendarID);
const embedURL = `https://calendar.google.com/calendar/embed?src=${source}&ctz=America%2FToronto`;
const subscribeURL = `https://calendar.google.com/calendar/u/0/r?cid=${source}`;

export default function CalendarPage() {
  return (
    <main id="main" className="calendarpage">
      <PageMeta path="/calendar" />
      <div className="calendarpage__inner container">
        <section className="calendarpage__intro">
          <div className="calendarpage__icon" aria-hidden="true">
            <CalendarDays size={28} />
          </div>
          <span className="eyebrow mono-label">Team calendar</span>
          <h1>Find the next place we are building.</h1>
          <p>See upcoming meetings and events. Subscribe to keep them in your own calendar.</p>
          {calendarID ? (
            <div className="calendarpage__actions">
              <a
                href={embedURL}
                target="_blank"
                rel="noopener noreferrer"
                className="calendarpage__primary"
              >
                Open Google Calendar <ArrowUpRight size={16} />
              </a>
              <a
                href={subscribeURL}
                target="_blank"
                rel="noopener noreferrer"
                className="calendarpage__secondary"
              >
                Subscribe <CalendarPlus size={16} />
              </a>
            </div>
          ) : (
            <p className="calendarpage__status">Our team calendar will be available here soon.</p>
          )}
        </section>
        {calendarID && (
          <iframe
            title="BioTron team calendar"
            sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"
            src={embedURL}
            loading="lazy"
            referrerPolicy="no-referrer"
            className="calendarpage__embed"
          />
        )}
      </div>
    </main>
  );
}
