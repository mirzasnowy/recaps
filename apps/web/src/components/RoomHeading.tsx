import { PixelScene, type Scene } from './PixelArt';
import { RoomIllustration, type Illustration } from './RoomIllustration';
import './room-art.css';

export function RoomHeading({
  room,
  title,
  description,
  action,
  withTab = false,
  uploading,
}: {
  room: Illustration | Extract<Scene, 'settings' | 'usage'>;
  title: string;
  description?: string;
  action?: React.ReactNode;
  withTab?: boolean;
  uploading?: boolean;
}) {
  const item = withTab ? 'tab' : room;
  return (
    <header className="room-heading">
      <h1>{title}</h1>
      {description && <p className="muted mt-2">{description}</p>}
      {action && <div className="mt-3">{action}</div>}
      {item === 'tab' || item === 'usage' || item === 'settings' ? (
        <PixelScene key={item} item={item} />
      ) : (
        <RoomIllustration key={item} item={item} uploading={uploading} />
      )}
    </header>
  );
}
