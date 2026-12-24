import { useId } from 'react';
import { Fabric } from './Fabric';
import { friends } from './Cast';
import './room-illustration.css';

function Spark({ x, y, color, size = 1 }: { x: number; y: number; color: string; size?: number }) {
  return (
    <path
      transform={`translate(${x} ${y}) scale(${size})`}
      d="M-12 0H12M0-12V12"
      stroke={color}
      strokeWidth="11"
      strokeLinecap="round"
    />
  );
}

function Microphone({ id }: { id: string }) {
  return (
    <g filter={`url(#${id})`}>
      <Spark x={43} y={32} color="#94a1ff" size={0.85} />
      <Spark x={272} y={43} color="#ffaece" size={0.67} />
      {[68, 142, 82, 82, 142, 68].map((h, i) => (
        <rect
          key={i}
          className="pixel-bar"
          style={{ animationDelay: i * 68 + 'ms' }}
          x={[13, 45, 77, 281, 313, 345][i]}
          y={(i < 3 ? 123 : 140) - h / 2}
          width="26"
          height={h}
          rx="13"
          fill={`url(#${id}-pastel)`}
        />
      ))}
      <g className="pixel-item">
        <path
          d="M192 182v52M131 116a61 61 0 0 0 122 0"
          fill="none"
          stroke={`url(#${id}-pastel)`}
          strokeWidth="22"
          strokeLinecap="round"
        />
        <rect x="140" y="222" width="104" height="28" rx="14" fill={`url(#${id}-pastel)`} />
        <rect x="146" y="6" width="92" height="154" rx="46" fill={`url(#${id}-pastel)`} />
        {[52, 75, 98].map((y) => (
          <g key={y} transform={`translate(0 ${y})`} fill="none" strokeLinecap="round">
            <path d="M149 5q43 15 86 0" stroke="#fff2fd" strokeWidth="5" opacity=".55" />
            <path d="M149 0q43 15 86 0" stroke="#714996" strokeWidth="7" opacity=".65" />
          </g>
        ))}
      </g>
    </g>
  );
}

function UploadCloud({ id }: { id: string }) {
  return (
    <>
      <defs>
        <mask id={id + '-cutout'} maskUnits="userSpaceOnUse" x="0" y="0" width="384" height="256">
          <rect width="384" height="256" fill="white" />
          <path
            className="cloud-arrow"
            d="M137 121L188 62Q192 57 197 62L245 121Q248 126 242 126H211V190Q211 195 206 195H178Q173 195 173 190V126H140Q134 126 137 121Z"
            fill="black"
          />
        </mask>
      </defs>
      <g filter={`url(#${id})`} className="pixel-item">
        <Spark x={21} y={51} color="#91a7ff" size={1.15} />
        <Spark x={337} y={65} color="#ffbf91" size={0.86} />
        <path
          fill={`url(#${id}-pastel)`}
          mask={`url(#${id}-cutout)`}
          d="M49 90C66 5 147-21 210 38C267 27 319 59 329 112C393 145 368 226 306 226Q257 252 179 251Q137 250 115 230C5 227-10 126 49 90Z"
        />
      </g>
    </>
  );
}

function ReferenceNote() {
  return (
    <>
      <ellipse cx="302" cy="244" rx="73" ry="9" fill="#849fd0" opacity=".23" />
      <image
        className="note-bima"
        href={`/images/${friends[1]}.webp`}
        x="210"
        y="70"
        width="184"
        height="184"
      />
      <g className="note-balloon">
        <path
          fill="#dfcdf8"
          d="M51 28H168Q205 28 205 66V93L226 114L201 137L198 133Q187 150 168 150H51Q13 150 13 112V66Q13 28 51 28Z"
        />
        <path fill="#311b45" d="M42 75L49 57H58L52 75ZM56 75L63 57H72L66 75Z" />
        <rect className="note-line" x="94" y="70" width="80" height="10" rx="5" fill="#916ab8" />
        <rect className="note-line" x="94" y="95" width="52" height="11" rx="5.5" fill="#916ab8" />
      </g>
    </>
  );
}

function Disguise({ id }: { id: string }) {
  const pastel = `url(#${id}-pastel)`;
  return (
    <g filter={`url(#${id})`}>
      <Spark x={43} y={37} color="#99a8ff" size={0.85} />
      <Spark x={305} y={63} color="#ffbc92" size={0.68} />
      <g className="private-hat">
        <ellipse cx="192" cy="107" rx="151" ry="34" fill={pastel} />
        <ellipse cx="192" cy="98" rx="99" ry="24" fill="#86519c" opacity=".35" />
        <path fill={pastel} d="M99 91L110 43C121-6 259-6 272 43L286 93Q191 131 99 91Z" />
        <path fill="#fff0fd" opacity=".84" d="M104 74C134 96 250 96 280 74L286 96C250 122 133 122 98 96Z" />
      </g>
      <g className="private-glasses" stroke={pastel} strokeWidth="18" fill="none">
        <path d="M59 170l12 7m84 11q17-20 35 3m83 8 74-25" strokeLinecap="round" />
        <circle cx="111" cy="190" r="41" />
        <circle cx="231" cy="201" r="41" />
        <path
          className="lens-glint"
          d="M87 182q5-14 19-17m101 28q5-14 19-17"
          stroke="#fff"
          strokeWidth="7"
          strokeLinecap="round"
        />
      </g>
    </g>
  );
}

// Center each silhouette in the same 2:1 frame, allowing for the fabric edges.
const illustrations = {
  live: { Drawing: Microphone, viewBox: '-64 0 512 256' },
  upload: { Drawing: UploadCloud, viewBox: '-64 0 512 256' },
  references: { Drawing: ReferenceNote, viewBox: '-30 24 448 224' },
  private: { Drawing: Disguise, viewBox: '-64 0 512 256' },
};
export type Illustration = keyof typeof illustrations;

export function RoomIllustration({ item, uploading }: { item: Illustration; uploading?: boolean }) {
  const id = useId();
  const { Drawing, viewBox } = illustrations[item];
  return (
    <svg
      className="room-illustration"
      data-art={item}
      data-uploading={uploading}
      aria-hidden="true"
      viewBox={viewBox}
    >
      {item !== 'references' && (
        <defs>
          <Fabric id={id} />
          <linearGradient id={id + '-pastel'} gradientUnits="userSpaceOnUse" x1="48" y1="206" x2="333" y2="36">
            <stop stopColor="#7bbfff" />
            <stop offset=".28" stopColor="#a9a1ff" />
            <stop offset=".52" stopColor="#e4a4ff" />
            <stop offset=".75" stopColor="#ff9fc1" />
            <stop offset="1" stopColor="#ffcb91" />
          </linearGradient>
        </defs>
      )}
      <Drawing id={id} />
    </svg>
  );
}
