// Franja de baldosas (rombos). Cada una sube y baja sobre su propio eje.
// Se crean de sobra para cubrir pantallas anchas; las que no caben se recortan.
const TILE_COUNT = 100;

export function Tiles() {
  return (
    <div className="baldosas">
      {Array.from({ length: TILE_COUNT }, (_, i) => (
        // El número de baldosa desfasa su animación y crea el efecto de ola.
        <span key={i} className="baldosa" style={{ "--i": i }} />
      ))}
    </div>
  );
}
