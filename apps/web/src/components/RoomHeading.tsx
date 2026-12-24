import { PixelScene, type Scene } from './PixelArt';
import './room-art.css';

export function RoomHeading({
  room,
  title,
  description,
  withTab = false,
}: {
  room: Exclude<Scene, 'tab'>;
  title: string;
  description?: string;
  withTab?: boolean;
}) {
  const item = withTab ? 'tab' : room;
  return (
    <header className="room-heading">
      <h1>{title}</h1>
      {description && <p className="muted mt-2">{description}</p>}
      <PixelScene key={item} item={item} />
    </header>
  );
}
