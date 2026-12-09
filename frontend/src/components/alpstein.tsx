import type { CSSProperties } from "react"

/**
 * Painted-style panorama of the Alpstein with the Säntis (and its antenna) at dusk,
 * as seen from St. Gallen. Pure SVG: no image file, no licence question, scales to any width.
 * Edges get a slight brush wobble (displacement) and the whole picture a paper grain. The brushed shapes
 * reach past the picture at the sides and the bottom, so only their top edge wobbles: at the bottom edge
 * the wobble let the darker hills show through as ragged streaks (feedback CS 1, 9.12.2026).
 */
export function Alpstein({ className }: { className?: string }) {
  const rise = (delay: number, distance = 28) =>
    ({ "--delay": `${delay}ms`, "--rise": `${distance}px` }) as CSSProperties

  return (
    <svg
      className={className}
      viewBox="0 0 1440 900"
      preserveAspectRatio="xMaxYMax slice"
      role="img"
      aria-label="Painted panorama of the Alpstein with the Säntis at dusk"
    >
      <defs>
        <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#cfc8e6" />
          <stop offset="0.38" stopColor="#e9d7e3" />
          <stop offset="0.62" stopColor="#f7dcc6" />
        </linearGradient>
        <radialGradient id="glow" cx="0.72" cy="0.55" r="0.45">
          <stop offset="0" stopColor="#fff0dc" stopOpacity="0.95" />
          <stop offset="1" stopColor="#fff0dc" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="far" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#a497c3" />
          <stop offset="0.5" stopColor="#b8acd0" />
        </linearGradient>
        <linearGradient id="meadow" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#d6dcbd" />
          <stop offset="0.35" stopColor="#eceedc" />
          <stop offset="1" stopColor="#ffffff" />
        </linearGradient>
        <filter id="brush" x="-5%" y="-5%" width="110%" height="110%">
          <feTurbulence type="fractalNoise" baseFrequency="0.012 0.04" numOctaves="3" seed="7" />
          <feDisplacementMap in="SourceGraphic" scale="9" />
        </filter>
        <filter id="soft">
          <feGaussianBlur stdDeviation="1.4" />
        </filter>
        <filter id="cloud" x="-20%" y="-50%" width="140%" height="200%">
          <feGaussianBlur stdDeviation="18" />
        </filter>
        <filter id="grain">
          <feTurbulence type="fractalNoise" baseFrequency="0.85" numOctaves="2" seed="3" />
          <feColorMatrix values="0 0 0 0 0.11  0 0 0 0 0.1  0 0 0 0 0.13  0 0 0 0.5 0" />
        </filter>
      </defs>

      <rect width="1440" height="900" fill="url(#sky)" />
      <rect width="1440" height="900" fill="url(#glow)" />
      <g filter="url(#cloud)" fill="#ffffff" opacity="0.55">
        <ellipse cx="300" cy="230" rx="220" ry="26" />
        <ellipse cx="1160" cy="170" rx="260" ry="22" />
        <ellipse cx="760" cy="120" rx="180" ry="16" opacity="0.6" />
      </g>

      {/* Alpstein with Säntis (2502 m) */}
      <g className="ridge" style={rise(0, 18)} filter="url(#soft)">
        <path
          filter="url(#brush)"
          fill="url(#far)"
          d="M-60,660 L0,660 C60,655 110,648 160,640 C280,620 360,590 460,600 C540,608 590,570 660,550 C720,532 760,560 810,540 L880,500 L930,515 L980,460 L1020,438 L1040,416 L1060,440 L1100,470 L1135,455 L1170,446 L1205,480 L1250,492 L1300,530 L1360,540 L1440,585 L1500,585 L1500,960 L-60,960 Z"
        />
        {/* Säntis transmitter tower and summit building */}
        <path d="M1036.5,418 L1038.5,382 L1041.5,382 L1043.5,418 Z" fill="#8a7eab" />
        <line x1="1040" y1="383" x2="1040" y2="362" stroke="#8a7eab" strokeWidth="1.6" strokeLinecap="round" />
        <rect x="1032" y="414" width="16" height="8" rx="1.5" fill="#9a8fba" />
      </g>

      {/* Appenzell hills */}
      <path
        className="ridge"
        style={rise(140)}
        filter="url(#brush)"
        fill="#8e89ad"
        d="M-60,670 L0,670 C140,630 260,655 360,640 C470,623 540,670 660,660 C780,650 840,615 960,630 C1080,645 1160,610 1280,625 C1360,635 1400,645 1440,640 L1500,640 L1500,960 L-60,960 Z"
      />
      <path
        className="ridge"
        style={rise(280)}
        filter="url(#brush)"
        fill="#8f9c7b"
        d="M-60,730 L0,730 C160,680 300,705 420,690 C560,672 640,730 800,720 C940,710 1040,670 1180,685 C1300,698 1380,680 1440,690 L1500,690 L1500,960 L-60,960 Z"
      />
      <path
        className="ridge"
        style={rise(420, 36)}
        filter="url(#brush)"
        fill="url(#meadow)"
        d="M-60,775 L0,775 C220,735 420,760 640,750 C860,740 1060,715 1260,733 C1340,741 1400,750 1440,753 L1500,753 L1500,960 L-60,960 Z"
      />

      <rect width="1440" height="900" filter="url(#grain)" opacity="0.16" />
    </svg>
  )
}
