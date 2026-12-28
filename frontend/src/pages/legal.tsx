import type { ReactNode } from "react"
import { Link } from "react-router"

import { SiteFooter } from "@/components/site-footer"
import { SiteHeader } from "@/components/site-header"

/**
 * Imprint and privacy policy (feedback CS 1, 9.12.2026). Responsible: CS 1 and CS 2. Every fact
 * here comes from the runbook (NFR-5), the threat model and the ADRs: change them together.
 */

// Forwarded by Forward Email to the inboxes of CS 1 and CS 2 (runbook, «Eigene Domain»).
const CONTACT_EMAIL = "hello@sanktready.ch"
const UPDATED = "28 December 2026"

function LegalPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex min-h-svh flex-col">
      <SiteHeader />
      <main className="mx-auto w-full max-w-[44rem] flex-1 px-4 pt-10 pb-16 sm:px-6 sm:pt-14">
        <h1 className="text-title font-normal">{title}</h1>
        <p className="mt-3 text-sm text-muted-foreground">Last updated: {UPDATED}</p>
        <div className="mt-10 space-y-10 leading-relaxed">{children}</div>
      </main>
      <SiteFooter />
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className="text-xl font-medium tracking-[-0.02em]">{title}</h2>
      {children}
    </section>
  )
}

function List({ children }: { children: ReactNode }) {
  return <ul className="list-disc space-y-2 pl-5 marker:text-muted-foreground">{children}</ul>
}

function Contact() {
  return (
    <a href={`mailto:${CONTACT_EMAIL}`} className="underline underline-offset-4">
      {CONTACT_EMAIL}
    </a>
  )
}

export function ImprintPage() {
  return (
    <LegalPage title="Imprint">
      <p>
        Sankt Ready (sanktready.ch) is a student project in the course “AI for Programming” at the
        University of St. Gallen (HSG). It is not an official service of the University of St. Gallen.
      </p>
      <Section title="Responsible for this website">
        <p>
          Thierry Suhner and Lukas Kapferer
          <br />
          c/o University of St. Gallen
          <br />
          Dufourstrasse 50
          <br />
          9000 St. Gallen, Switzerland
          <br />
          E-mail: <Contact />
        </p>
      </Section>
      <Section title="Liability">
        <p>
          Sankt Ready is free of charge. We write its content with care, but we cannot guarantee that
          it is complete, correct and up to date, or that the app is always available. We are not
          responsible for what students enter, such as profiles, setups and feedback, nor for the
          websites of others that the app links to, such as LinkedIn profiles or Microsoft Teams
          meetings.
        </p>
      </Section>
      <Section title="Logos and names">
        <p>
          The logos of esprit St. Gallen and HIC belong to these organisations. Sankt Ready shows them,
          with their consent, as organisations that use it.
        </p>
      </Section>
      <Section title="Privacy">
        <p>
          How we handle personal data is described in the{" "}
          <Link to="/privacy" className="underline underline-offset-4">
            privacy policy
          </Link>
          .
        </p>
      </Section>
    </LegalPage>
  )
}

export function PrivacyPage() {
  return (
    <LegalPage title="Privacy policy">
      <p>
        This policy explains which personal data Sankt Ready processes, why, where and for how long. It
        follows the Swiss Federal Act on Data Protection (FADP).
      </p>

      <Section title="1. Who is responsible">
        <p>
          Thierry Suhner and Lukas Kapferer run Sankt Ready as a student project in the course “AI for
          Programming” at the University of St. Gallen. For questions and requests about your data,
          write to <Contact />.
        </p>
      </Section>

      <Section title="2. What we process and why">
        <List>
          <li>
            <strong className="font-medium">Account:</strong> your HSG e-mail address and your
            password, which we store only as a hash. We need them to sign you in and to send you e-mails
            about your sessions. Until you click the link in the confirmation e-mail, your address,
            password hash and profile wait for up to 24 hours and are then deleted. Links to reset your
            password are valid for one hour, and your sign-ins are kept as long as they are valid.
          </li>
          <li>
            <strong className="font-medium">Profile:</strong> name, programme, semester, tracks (with
            your own text if you choose “Other”), languages, GPA, the firms of your internships, the
            firms you are preparing for and, if you add it, your LinkedIn link. All signed-in students
            see your profile when they search for a partner, <strong className="font-medium">including
            your GPA and semester</strong>; your internships only as a count per tier, never the firms.
            Your partner sees the same until your session has ended, and afterwards your name,
            programme, tracks, languages, the firms you are preparing for and your average ratings.
          </li>
          <li>
            <strong className="font-medium">CV (optional):</strong> if you upload your CV, the PDF goes
            to Claude, a language model of Anthropic, which runs on Amazon Bedrock in EU regions and
            suggests the values for your profile. You confirm or change each value. We do not store the
            PDF; Amazon Bedrock stores neither the PDF nor the answer and does not train on them.
          </li>
          <li>
            <strong className="font-medium">Slots, sessions and ratings:</strong> the slots you
            publish, your bookings, what you agree on for a session (focus, place, preparation), your
            proposals and cancellations, who ended a session early and when, and the ratings you give
            and receive. A rating cannot be changed once given. Others see only the averages for
            punctuality, engagement and preparation, from three ratings on, and how many ratings they
            come from; detailed feedback is visible only to the person it is about. Your partner gets
            your HSG e-mail address, for example to invite you to a Microsoft Teams meeting.
          </li>
          <li>
            <strong className="font-medium">Blacklist points:</strong> a late cancellation or a
            no-show gives points, and we store no-show reports. With more than three points you are
            suspended for four months; your coming sessions are then cancelled, and your partners get
            an e-mail that you can no longer take part, without the reason. Your points go back to zero
            when a suspension ends or 120 days after your last point.
          </li>
          <li>
            <strong className="font-medium">Calendars (optional):</strong> the link to a calendar you
            published, its name, when the app last read it and any error. Every 10 minutes the app reads
            it and stores only the start and end of your busy times in the next four weeks, so that your
            slots do not clash with them. The link stays on our server and is deleted when you remove
            the calendar. If you set them, we also store the times of the week you are available, and
            for your own feed of sessions to subscribe to, a hash of its secret link.
          </li>
          <li>
            <strong className="font-medium">Files for a session (optional):</strong> PDFs you add to
            a session. Only you and your partner can download them.
          </li>
          <li>
            <strong className="font-medium">Messages (optional):</strong> after a session you and your
            partner can write to each other under “Partners”. We store the text, when it was sent and when
            it was read; your partner sees the text and the time, but not whether you read theirs. The app
            shows messages only to the two of you, and we send no e-mails about them.
          </li>
          <li>
            <strong className="font-medium">Video call (optional):</strong> the call in the app uses
            the Zoom Video SDK. Audio, video, screen sharing and chat go through Zoom servers in Germany
            and the Netherlands and are not recorded. Zoom Communications (USA) also receives
            connection and device data (IP address, browser) and usage data of the SDK, processed in the
            USA. Zoom also gets your first name, shown to your partner in the call. We store a random
            name of the call for each session, when you confirmed the notice about it and when you first
            joined the call (this counts as showing up). If you do not want this, agree on a Microsoft
            Teams link instead.
          </li>
          <li>
            <strong className="font-medium">E-mails:</strong> we send e-mails and calendar invitations
            through Brevo (EU); only your address, the subject and the text go to Brevo, which keeps a
            log of each e-mail (recipient, subject and time) but not its text. Brevo also puts a tiny
            image into each e-mail. When your mail program loads it, Brevo receives your IP address, as
            with any image from the internet, and counts the opening only in its overall totals, not per
            person. If your mail program does not load images, Brevo does not see the opening. If you click
            “Unsubscribe” in one of our e-mails, Brevo stops delivering any of them, including those
            about your sessions; it does the same if you mark one as spam, if your mail server refuses
            our e-mails for good (hard bounce) or if we block your address at Brevo. The app reads
            Brevo's list of blocked addresses every 10 minutes and stores only since when yours is
            on it, whatever the reason, to tell you on your overview; “Receive e-mails again” there
            takes your address off the list, and the app deletes the time. If you delete your
            account, the app deletes the time too, but your address stays on Brevo's list until we
            take it off; write to {CONTACT_EMAIL} for that. Replies to
            noreply@sanktready.ch, such as “Accepted” or “Declined” from your calendar, go through
            Forward Email (USA) to the app, which keeps only whether you declined an invitation.
            E-mails to {CONTACT_EMAIL} go through Forward Email to our own inboxes.
          </li>
          <li>
            <strong className="font-medium">Technical data:</strong> to protect sign-in, e-mails and
            uploads from abuse, the server counts requests per IP address, per e-mail address and IP
            address, per student and per pair of students; these counts are kept in memory only. Totals
            per hour for all students together, without personal data, are kept in the database. Server
            logs record requests and errors and may contain your IP address. When you open a link from
            our posters or screens (sanktready.ch/s/…), the server adds one to the count of that day and
            sends you on to this website; the count is only a number, and no cookie is set.
          </li>
        </List>
      </Section>

      <Section title="3. Where your data is stored">
        <p>
          The app, its database and its logs run on Microsoft Azure in the region Poland Central (EU).
          The exceptions are the video call and replies to our e-mail addresses, described above, which
          involve the USA, and Brevo's network provider Cloudflare (section 4).
        </p>
      </Section>

      <Section title="4. Service providers">
        <List>
          <li>Microsoft (Azure): hosting, database, logs; Poland, EU</li>
          <li>
            Brevo: sending e-mails; servers in France and Belgium (EU), behind Cloudflare (USA) as network
            and firewall provider, with servers in the USA and the EU, under the Data Privacy Framework and
            standard contractual clauses
          </li>
          <li>Amazon Web Services (Amazon Bedrock): reading an uploaded CV; EU regions</li>
          <li>Zoom Communications: the optional video call; servers in Germany and the Netherlands, connection and usage data in the USA</li>
          <li>Forward Email: replies to noreply@ and e-mails to {CONTACT_EMAIL}; USA</li>
        </List>
        <p>
          The USA may not protect personal data as well as Swiss law does. Forward Email is not
          certified under the Swiss-U.S. Data Privacy Framework, and we have no contract with it on
          data protection; only e-mails you send to our addresses take this route.
        </p>
      </Section>

      <Section title="5. Cookies and storage in your browser">
        <List>
          <li>
            One cookie keeps you signed in. It is technically necessary and is deleted when you log out;
            otherwise it expires after 14 days.
          </li>
          <li>
            While you create your profile, the form keeps a draft in this browser tab, never your
            password.
          </li>
          <li>
            For the video call, your browser remembers the camera and microphone you chose, and the Zoom
            SDK keeps data of the call in the tab. The app removes both when you log out.
          </li>
        </List>
        <p>
          No tracking, no analytics, no advertising on this website. The links on our posters and screens
          are only counted per day, without a cookie (section 2, “Technical data”). Our e-mails are
          different: Brevo counts how many of them are opened, in its overall totals only (section 2,
          “E-mails”).
        </p>
      </Section>

      <Section title="6. How long we keep your data">
        <List>
          <li>Your profile and your sessions: as long as your account exists.</li>
          <li>
            Files for a session: until 7 days after the session; at once if it is cancelled.
          </li>
          <li>
            Messages between partners: until one of the two deletes their account; then all messages between
            them are deleted, for both. If a no-show report leaves the two without a past session, the app no longer
            shows the messages, but they stay stored until then.
          </li>
          <li>Busy times of your calendars: only the next four weeks, read again every 10 minutes.</li>
          <li>
            Server logs: 30 days. Brevo keeps its log of sent e-mails for one month; Forward Email keeps
            logs of failed deliveries for 7 days.
          </li>
          <li>
            When you delete your account (on your profile page), your coming sessions are cancelled;
            less than 24 hours before a session this gives a blacklist point as usual. Your profile,
            free slots, calendars, files and all messages you sent or received are deleted. Of the ratings you received, the scores and the
            feedback are deleted; that a rating was given, and a no-show report, stay. Past sessions and
            the ratings you gave stay for your partners, shown as “Deleted account”. A keyed hash of your
            address stays while your points count, and until 7 days after your last session, when a
            no-show can still be reported, also without points; so points cannot be removed by signing
            up again. If Brevo blocks your address, it stays on Brevo's list until we take it off
            (section 2). Backups of the database are kept for 7 days.
          </li>
        </List>
      </Section>

      <Section title="7. Your rights">
        <p>
          You can ask us which data we have about you, have wrong data corrected and have your data
          deleted. You can change most of it yourself on your profile page and delete your account
          there. For everything else, write to <Contact />. You can also complain to the Federal Data
          Protection and Information Commissioner (FDPIC,{" "}
          <a href="https://www.edoeb.admin.ch" className="underline underline-offset-4">
            edoeb.admin.ch
          </a>
          ).
        </p>
      </Section>

      <Section title="8. Changes">
        <p>
          We update this policy when the app changes how it handles data. The date at the top shows the
          last change.
        </p>
      </Section>
    </LegalPage>
  )
}
