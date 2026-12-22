import { ArrowRight, FileSearch } from "lucide-react";

const hand = `
  M 5 75 C 29 71 49 67 59 56
  C 64 50 62 45 58 39 C 55 34 58 31 62 34
  C 66 37 69 41 72 43
  C 70 36 66 28 65 23 C 64 18 69 16 72 21 L 80 36
  C 78 29 73 18 73 13 C 73 8 78 8 80 13 L 88 32
  C 87 24 83 12 84 8 C 85 4 90 5 91 10 L 97 31
  C 97 25 94 17 95 14 C 96 10 101 11 102 16
  C 105 27 108 34 108 42 L 108 48
  C 108 57 103 64 95 71 C 78 86 46 99 13 107
`;
const contactRays = ["M103 18 l-4 -6", "M110 15 v-8", "M117 18 l4 -6"];

export function Loading({ children }: { children: string }) {
  return (
    <div className="loading" role="status">
      <svg
        aria-hidden="true"
        viewBox="-8 0 248 130"
        fill="none"
        stroke="currentColor"
        strokeWidth="2.7"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <g className="hand-left">
          <g transform="translate(20 24) scale(.82)" strokeWidth="3.1">
            <path d={hand} />
          </g>
        </g>
        <g className="hand-right">
          <g transform="translate(218.9 13) scale(-1 1)">
            <path d={hand} />
          </g>
        </g>
        <g strokeWidth="2.4">
          {contactRays.map((d) => (
            <path key={d} d={d} pathLength="1" className="contact" />
          ))}
        </g>
      </svg>
      <span>{children}</span>
    </div>
  );
}

export function NotFound({
  title = "این صفحه پیدا نشد",
  back = "/#/",
  label = "بازگشت به خانه",
}: {
  title?: string;
  back?: string;
  label?: string;
}) {
  return (
    <section className="not-found card">
      <div className="missing-mark" aria-hidden="true">
        <FileSearch size={46} strokeWidth={1.4} />
      </div>
      <span className="error-number">۴۰۴</span>
      <h1>{title}</h1>
      <p>نشانی را بررسی کنید یا از مسیر زیر ادامه دهید.</p>
      <a className="primary" href={back}>
        <ArrowRight size={17} />
        {label}
      </a>
    </section>
  );
}
