// Legacy helpers still used by the About page (to be replaced in Stage B).

/** Glossy app-icon style tile. */
export function Tile({ bg, children, style, size }) {
  return (
    <div className="tile" style={{ background: bg, width: size, ...style }}>
      {children}
    </div>
  );
}

export const tileBg = {
  data: "radial-gradient(120% 120% at 30% 20%, #f4f4f4 0%, #bdbdbd 55%, #7d7d7d 100%)",
  parity: "radial-gradient(120% 120% at 30% 20%, #c6f1ff 0%, #4dc5e5 50%, #1d6e86 100%)",
  lost: "radial-gradient(120% 120% at 30% 20%, #ffb3b3 0%, #ff3333 55%, #8a0f0f 100%)",
  green: "radial-gradient(120% 120% at 30% 20%, #d7f5c6 0%, #63ad45 55%, #2b5a1b 100%)",
  yellow: "radial-gradient(120% 120% at 30% 20%, #fff7c2 0%, #e9d352 55%, #8a7714 100%)",
  pink: "radial-gradient(120% 120% at 30% 20%, #ffe6ff 0%, #f9abff 50%, #a13fa8 100%)",
  charcoal: "radial-gradient(120% 120% at 30% 20%, #8a8a8a 0%, #3c3c3c 55%, #111 100%)",
  blue: "radial-gradient(120% 120% at 30% 20%, #c6f1ff 0%, #4dc5e5 50%, #1d6e86 100%)",
};
