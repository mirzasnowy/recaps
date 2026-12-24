import './pixel-art.css';

// All the drawings use whole cells so they stay legible at thumbnail size.
const items = {
  live: (
    <>
      <path fill="#9864cc" d="M10 1h6v2h2v11h-2v2h-6v-2H8V3h2z" />
      <path fill="#dcb4ff" d="M10 1h5v2h1v10H9V3h1z" />
      <path fill="#8453be" d="M8 6h4v1H8zm0 3h4v1H8zm6-3h4v1h-4zm0 3h4v1h-4z" />
      <path fill="#af91f6" d="M5 11h2v5h2v1h8v-1h2v-5h2v6h-2v2h-5v3h4v2H8v-2h4v-3H7v-2H5z" />
      <path fill="#fff" d="M10 3h3v1h-3z" />
    </>
  ),
  tab: (
    <>
      <path fill="#9769cb" d="M1 4h24v15H14v2h5v2H7v-2h5v-2H1z" />
      <path fill="#d6c0ff" d="M3 6h20v11H3z" />
      <path fill="#805bb5" d="M6 11h2v2H6zm3-2h2v6H9zm3-2h2v9h-2zm3 3h2v4h-2zm3 1h2v2h-2z" />
    </>
  ),
  upload: (
    <>
      <path fill="#548ddc" d="M1 11h2V9h3V6h2V4h9v2h3v4h3v2h2v6h-2v2H3v-2H1z" />
      <path fill="#aadfff" d="M1 11h3V9h3V6h2V4h8v3h2v4h3v2h2v3h-2v2H3v-2H1z" />
      <path fill="#f6fdff" d="M9 6h6v1H9zm-5 5h3v2H4z" />
      <path fill="#5262bf" d="M11 23V15H7v-2h2v-2h2V9h4v2h2v2h2v2h-4v8z" />
      <path fill="#8b90ff" d="M11 15h2v8h-2z" />
    </>
  ),
  references: (
    <>
      <path fill="#c75c40" d="M2 17h22v7H2z" />
      <path fill="#ffab55" d="M5 10h18v7H5z" />
      <path fill="#aa81d9" d="M3 3h18v7H3z" />
      <path fill="#fff1cf" d="M6 5h15v3H6zm-1 7h15v3H5zm1 7h18v3H6z" />
      <path fill="#e96782" d="M16 5h3v6h-1V9h-2z" />
      <path fill="#fccd61" d="M8 19h3v6H8z" />
    </>
  ),
  private: (
    <>
      <path fill="#ad668f" d="M5 14V6h2V3h2V1h8v2h2v3h2v8h-4V6h-2V5h-4v1H9v8z" />
      <path fill="#ffd1d7" d="M6 11V6h2V4h2V2h6v2h-6v2H8v5z" />
      <path fill="#c24f7a" d="M3 10h20v13h-2v2H5v-2H3z" />
      <path fill="#ff9cae" d="M3 10h19v11h-2v1H5v-1H3z" />
      <path fill="#ffe3d6" d="M4 11h15v1H4zm1 2h1v5H5z" />
      <path fill="#843054" d="M11 14h4v3h-1v3h-2v-3h-1z" />
    </>
  ),
  settings: (
    <>
      <path fill="#8875d0" d="M3 5h20v3H3zm0 7h20v3H3zm0 7h20v3H3z" />
      <path fill="#b2dbff" d="M6 3h6v7H6zm9 7h6v7h-6zM9 17h6v7H9z" />
      <path fill="#fff" d="M7 4h4v2H7zm9 7h4v2h-4zm-6 7h4v2h-4z" />
    </>
  ),
  usage: (
    <>
      <path fill="#7766c4" d="M2 14h6v9H2zm8-6h6v15h-6zm8-6h6v21h-6z" />
      <path fill="#80c4fa" d="M2 14h5v7H2z" />
      <path fill="#d5a8ff" d="M10 8h5v13h-5z" />
      <path fill="#ffb791" d="M18 2h5v19h-5z" />
    </>
  ),
};

export type Scene = keyof typeof items;

export function PixelScene({ item }: { item: Scene }) {
  return (
    <svg aria-hidden="true" viewBox="0 0 64 30" className="pixel-scene" shapeRendering="crispEdges">
      <g transform="translate(19 2)" className="pixel-item">
        {items[item]}
      </g>
      {item === 'live' || item === 'tab' ? (
        [2, 4, 7, 4, 2, 5].map((level, i) => (
          <path
            fill={i < 3 ? '#a5baff' : '#c299ed'}
            key={i}
            className="pixel-bar"
            style={{ animationDelay: i * 68 + 'ms' }}
            d={`M${2 + 3 * i} ${15 - level}h2v${level * 2}h-2z M${60 - 3 * i} ${15 - level}h2v${level * 2}h-2z`}
          />
        ))
      ) : (
        <>
          <path fill="#9e92e6" d="M9 6h2v3h3v2h-3v3H9v-3H6V9h3zm44 14h2v2h2v2h-2v2h-2v-2h-2v-2h2z" />
          <path
            className="pixel-glint"
            fill="#ffc67c"
            d="M50 3h2v3h3v2h-3v3h-2V8h-3V6h3zM15 20h2v2h2v2h-2v2h-2v-2h-2v-2h2z"
          />
          <path fill="#ee9da7" d="M17 4h2v2h-2zm42 9h2v2h-2zM3 17h2v2H3z" />
        </>
      )}
    </svg>
  );
}
