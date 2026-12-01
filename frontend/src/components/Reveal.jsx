import { Fragment, createElement, useEffect, useRef, useState } from "react";

/** Adds `in` once the element scrolls into view (one-shot). */
export function useInView(options = { rootMargin: "0px 0px -12% 0px", threshold: 0.05 }) {
  const ref = useRef(null);
  const [inView, setInView] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || inView) return;
    const io = new IntersectionObserver(([e]) => {
      if (e.isIntersecting) { setInView(true); io.disconnect(); }
    }, options);
    io.observe(el);
    return () => io.disconnect();
  }, [inView]);
  return [ref, inView];
}

/** Heading whose words slide up out of a mask, staggered. Screen readers get the plain text. */
export function SplitHeading({ as = "h2", className = "h2", children, style, delay = 0 }) {
  const [ref, inView] = useInView();
  const text = String(children);
  const words = text.split(" ");
  return createElement(
    as,
    { ref, className, style },
    <>
      <span className="sr-only">{text}</span>
      <span className={`split${inView ? " in" : ""}`} aria-hidden="true">
        {words.map((w, i) => (
          <Fragment key={i}>
            <span className="w"><span style={{ "--i": i + delay }}>{w}</span></span>
            {i < words.length - 1 ? " " : ""}
          </Fragment>
        ))}
      </span>
    </>,
  );
}

/** Fades and lifts its children in when visible. */
export function Reveal({ as = "div", delay = 0, className = "", style, children, ...rest }) {
  const [ref, inView] = useInView();
  return createElement(
    as,
    { ref, className: `reveal${inView ? " in" : ""} ${className}`, style: { "--d": `${delay}ms`, ...style }, ...rest },
    children,
  );
}

export function Caption({ children, className = "" }) {
  return <Reveal as="span" className={`caption ${className}`}>{children}</Reveal>;
}
