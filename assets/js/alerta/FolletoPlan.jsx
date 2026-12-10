// Folleto que ocupa el recuadro del plan de prevención.
import folleto from "../../images/incendio.alert.png";

export function FolletoPlan() {
  return (
    <img
      src={folleto}
      alt="Folleto de prevención de incendios forestales: conoce, reduce y prepárate"
      className="h-full min-h-0 w-full object-contain"
    />
  );
}
