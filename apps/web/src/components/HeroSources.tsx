import { friends } from './Cast';
import { Fabric } from './Fabric';

function Plush({ id, colors }: { id: string; colors: [string, string, string] }) {
  return (
    <radialGradient id={id} cx=".36" cy=".2" r=".84">
      <stop stopColor={colors[0]} />
      <stop offset=".64" stopColor={colors[1]} />
      <stop offset="1" stopColor={colors[2]} />
    </radialGradient>
  );
}

function Camcorder() {
  return (
    <>
      <defs>
        <Plush id="mint-body" colors={['#c1ffe4', '#5ae0ad', '#139577']} />
        <Plush id="mint-lens" colors={['#67e6c8', '#23b098', '#126c68']} />
      </defs>
      <path
        d="M28 42V29Q28 16 41 16H62"
        stroke="#218978"
        strokeWidth="13"
        strokeLinecap="round"
        fill="none"
      />
      <path d="M77 56L107 36Q119 28 119 46V94Q119 110 107 103L77 84Z" fill="url(#mint-lens)" />
      <rect className="source-raised" x="7" y="32" width="84" height="76" rx="24" fill="url(#mint-body)" />
      <rect x="19" y="46" width="58" height="48" rx="15" fill="#16665f" />
      <path d="M44 58Q39 55 39 62V79Q39 85 45 82L60 73Q66 70 60 67Z" fill="#e5ffeb" />
      <circle cx="76" cy="32" r="9" fill="#ffd178" />
    </>
  );
}

function Webcam() {
  return (
    <>
      <defs>
        <Plush id="webcam-body" colors={['#c1edff', '#5aaeff', '#2958c8']} />
        <Plush id="webcam-glass" colors={['#637acc', '#29356f', '#171d40']} />
      </defs>
      <path d="M64 77V109M35 111H93" fill="none" stroke="#3959ac" strokeWidth="16" strokeLinecap="round" />
      <rect x="7" y="13" width="114" height="83" rx="38" fill="url(#webcam-body)" />
      <circle cx="64" cy="54" r="34" fill="#c8edff" />
      <circle cx="64" cy="54" r="26" fill="url(#webcam-glass)" />
      <circle cx="55" cy="44" r="8" fill="#fff" />
      <circle cx="76" cy="64" r="4" fill="#93c6ff" />
      <circle cx="106" cy="46" r="6" fill="#adffcb" />
    </>
  );
}

function Huddle() {
  return (
    <>
      <defs>
        <Plush id="huddle-lilac" colors={['#f5deff', '#c298ff', '#8359ca']} />
        <Plush id="huddle-violet" colors={['#c5bfff', '#8e7bea', '#5d46ac']} />
        <Plush id="huddle-orchid" colors={['#ffdbff', '#d38af2', '#953dbb']} />
      </defs>
      {['violet', 'orchid', 'lilac'].map((tone, i) => (
        <g
          key={tone}
          transform={
            ['translate(28 50) rotate(-9)', 'translate(100 50) rotate(9)', 'translate(64 80) scale(1.15)'][i]
          }
        >
          <g fill={'url(#huddle-' + tone + ')'} className="source-raised">
            <path d="M-5-21Q-10-38 3-38Q14-38 5-22Z" />
            <rect x="-25" y="-26" width="50" height="57" rx="24" />
          </g>
          <g fill="#35214c">
            <ellipse cx="-9" cy="-4" rx="4.5" ry="6" />
            <ellipse cx="9" cy="-4" rx="4.5" ry="6" />
          </g>
          <path d="M-6 9Q0 16 6 9" fill="none" stroke="#462052" strokeWidth="4" strokeLinecap="round" />
        </g>
      ))}
    </>
  );
}

function Conversation() {
  return (
    <>
      <defs>
        <Plush id="talk-balloon" colors={['#fff', '#f4ecff', '#cbb0f8']} />
      </defs>
      <path
        d="M48 6H81Q100 6 100 24Q100 42 81 42H59L47 52V42Q29 41 29 24Q29 6 48 6Z"
        fill="url(#talk-balloon)"
        className="source-raised"
      />
      {[49, 64, 79].map((x) => (
        <circle key={x} cx={x} cy="24" r="5" fill="#8052b6" />
      ))}
      <image href={`/images/${friends[2]}.webp`} x="-6" y="46" width="77" height="77" />
      <image
        href={`/images/${friends[0]}.webp`}
        x="-137"
        y="36"
        width="88"
        height="88"
        transform="scale(-1 1)"
      />
    </>
  );
}

function SlideBoard() {
  return (
    <>
      <defs>
        <Plush id="board-frame" colors={['#ffc590', '#ff884d', '#c45227']} />
        <Plush id="board-paper" colors={['#fffce7', '#fff1cf', '#ffd19f']} />
      </defs>
      <path d="M64 74L39 112M64 74L89 112" stroke="#c56431" strokeWidth="13" strokeLinecap="round" />
      <rect x="10" y="19" width="108" height="75" rx="16" fill="url(#board-frame)" />
      <rect x="20" y="26" width="88" height="57" rx="9" fill="url(#board-paper)" />
      <path
        d="M35 67L54 49L70 60L92 39"
        fill="none"
        stroke="#e86338"
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth="11"
      />
      <rect className="source-raised" x="6" y="10" width="116" height="20" rx="10" fill="url(#board-frame)" />
    </>
  );
}

function Notes() {
  return (
    <>
      <defs>
        <Plush id="notes-sheet" colors={['#b4eaff', '#74baff', '#497ae4']} />
        <Plush id="notes-pencil" colors={['#fff1a3', '#ffc346', '#de7f25']} />
      </defs>
      <g transform="rotate(-7 57 64)">
        <rect x="16" y="10" width="83" height="106" rx="18" fill="url(#notes-sheet)" />
        <path d="M35 35H79M35 55H71M35 75H50" stroke="#f1f9ff" strokeWidth="9" strokeLinecap="round" />
      </g>
      <g className="source-raised" transform="rotate(38 88 75)">
        <path d="M76 97H100L91 120Q88 125 85 120Z" fill="#ffe9c4" />
        <path d="M83 114H93L90 122Q88 125 86 122Z" fill="#4c3b46" />
        <rect x="76" y="18" width="24" height="86" rx="7" fill="url(#notes-pencil)" />
        <rect x="76" y="15" width="24" height="19" rx="7" fill="#fc8193" />
      </g>
    </>
  );
}

function DataTable() {
  return (
    <>
      <defs>
        <Plush id="data-grid" colors={['#a9f5c3', '#55d39f', '#189576']} />
        <Plush id="data-bar" colors={['#56dcc2', '#14927b', '#085649']} />
      </defs>
      <rect x="8" y="12" width="103" height="96" rx="19" fill="url(#data-grid)" />
      <path
        d="M19 38H100M19 61H100M19 84H100M41 39V98M72 39V98"
        stroke="#edfff1"
        strokeWidth="7"
        strokeLinecap="round"
      />
      <g className="source-raised" fill="url(#data-bar)">
        <rect x="49" y="83" width="19" height="34" rx="8" />
        <rect x="75" y="65" width="19" height="52" rx="8" />
        <rect x="101" y="47" width="19" height="70" rx="8" />
      </g>
    </>
  );
}

function RibbonPage() {
  return (
    <>
      <defs>
        <Plush id="ribbon-paper" colors={['#fff', '#fff9ec', '#dfc3b3']} />
        <Plush id="ribbon-red" colors={['#ff9e9d', '#f44d62', '#bb2549']} />
      </defs>
      <g transform="rotate(6 64 64)">
        <rect x="21" y="12" width="86" height="104" rx="17" fill="url(#ribbon-paper)" />
        <path d="M37 47H54M37 66H58M37 85H84" stroke="#b8a2ae" strokeWidth="8" strokeLinecap="round" />
        <path
          className="source-raised"
          fill="url(#ribbon-red)"
          d="M62 12Q62 7 69 7H90Q97 7 97 14V68Q97 76 91 71L79 61L68 71Q62 76 62 68Z"
        />
      </g>
    </>
  );
}

const sources = [
  ['Google Meet', '#96e2c5', Camcorder],
  ['Zoom', '#87caff', Webcam],
  ['Microsoft Teams', '#b0a6fa', Huddle],
  ['Tatap muka', '#dda7ff', Conversation],
  ['Microsoft PowerPoint', '#ffb296', SlideBoard],
  ['Microsoft Word', '#87caff', Notes],
  ['Microsoft Excel', '#83dbb2', DataTable],
  ['PDF', '#ffa7b1', RibbonPage],
] as const;

export function HeroSources() {
  return (
    <ul
      className="hero-sources"
      aria-label="Sumber audio dan dokumen referensi. Simpan presentasi Microsoft PowerPoint dan lembar kerja Microsoft Excel sebagai PDF sebelum diunggah."
    >
      {sources.map(([name, color, Drawing], index) => (
        <li key={name}>
          <span aria-hidden="true" style={{ color }}>
            <svg viewBox="0 0 128 128">
              <defs>
                <Fabric id={'source-fiber-' + index} miniature />
              </defs>
              <g filter={'url(#source-fiber-' + index + ')'}>
                <Drawing />
              </g>
            </svg>
          </span>
          {name}
        </li>
      ))}
    </ul>
  );
}
