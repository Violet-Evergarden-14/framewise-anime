import type { SVGProps } from "react";

type IconProps = SVGProps<SVGSVGElement> & { size?: number };

function Svg({ size = 16, children, ...rest }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.4}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

export const IconFlow = (p: IconProps) => (
  <Svg {...p}>
    <rect x="1.5" y="2.5" width="5" height="3.5" rx="0.5" />
    <rect x="9.5" y="2.5" width="5" height="3.5" rx="0.5" />
    <rect x="5.5" y="10" width="5" height="3.5" rx="0.5" />
    <path d="M6.5 4.25h3M4 6v2.2l4 1.8M12 6v2.2l-4 1.8" />
  </Svg>
);

export const IconCut = (p: IconProps) => (
  <Svg {...p}>
    <rect x="1.5" y="2.5" width="13" height="11" rx="0.8" />
    <path d="M1.5 6h13M1.5 10h13M5.5 2.5v11M10.5 2.5v11" />
  </Svg>
);

export const IconDocs = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3 1.8h7l3 3v9.4H3z" />
    <path d="M10 1.8v3h3M5.2 7.6h5.6M5.2 10h5.6M5.2 12.3h3.4" />
  </Svg>
);

export const IconLogs = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2 3.5h12M2 8h12M2 12.5h12" />
    <circle cx="4.2" cy="3.5" r="0.6" fill="currentColor" />
    <circle cx="4.2" cy="8" r="0.6" fill="currentColor" />
    <circle cx="4.2" cy="12.5" r="0.6" fill="currentColor" />
  </Svg>
);

export const IconSun = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="8" cy="8" r="3" />
    <path d="M8 1.2v1.6M8 13.2v1.6M1.2 8h1.6M13.2 8h1.6M3.2 3.2l1.1 1.1M11.7 11.7l1.1 1.1M12.8 3.2l-1.1 1.1M4.3 11.7l-1.1 1.1" />
  </Svg>
);

export const IconMoon = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13.2 9.6A5.6 5.6 0 0 1 6.4 2.8a5.6 5.6 0 1 0 6.8 6.8z" />
  </Svg>
);

export const IconClose = (p: IconProps) => (
  <Svg {...p}>
    <path d="M3.5 3.5l9 9M12.5 3.5l-9 9" />
  </Svg>
);

export const IconPlus = (p: IconProps) => (
  <Svg {...p}>
    <path d="M8 2.5v11M2.5 8h11" />
  </Svg>
);

export const IconMinus = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.5 8h11" />
  </Svg>
);

export const IconFit = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2 5.5V2h3.5M14 5.5V2h-3.5M2 10.5V14h3.5M14 10.5V14h-3.5" />
  </Svg>
);

export const IconPlay = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4.5 2.8l8 5.2-8 5.2z" fill="currentColor" stroke="none" />
  </Svg>
);

export const IconPause = (p: IconProps) => (
  <Svg {...p}>
    <path d="M4.5 3v10M11.5 3v10" strokeWidth={2.2} />
  </Svg>
);

export const IconEdit = (p: IconProps) => (
  <Svg {...p}>
    <path d="M10.8 2.4l2.8 2.8-8.2 8.2-3.4.6.6-3.4z" />
    <path d="M9.2 4l2.8 2.8" />
  </Svg>
);

export const IconUpload = (p: IconProps) => (
  <Svg {...p}>
    <path d="M8 10.5V2.6M4.8 5.6L8 2.4l3.2 3.2M2.5 11v2.2h11V11" />
  </Svg>
);

export const IconArrow = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.5 8h11M9.5 4l4 4-4 4" />
  </Svg>
);

export const IconBack = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13.5 8h-11M6.5 4l-4 4 4 4" />
  </Svg>
);

export const IconCheck = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.8 8.4l3.3 3.2 7.1-7.4" />
  </Svg>
);

export const IconStamp = (p: IconProps) => (
  <Svg {...p}>
    <path d="M5.2 2.2h5.6v3.4L12 8.2v2H4v-2l1.2-2.6zM2.5 12.6h11" />
  </Svg>
);

export const IconRefresh = (p: IconProps) => (
  <Svg {...p}>
    <path d="M13.2 8a5.2 5.2 0 1 1-1.6-3.8" />
    <path d="M13.4 2.2v2.8h-2.8" />
  </Svg>
);

export const IconTrash = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2.5 4.2h11M6 4.2V2.6h4v1.6M4 4.2l.6 9.2h6.8l.6-9.2M6.6 6.8v4.2M9.4 6.8v4.2" />
  </Svg>
);

export const IconEye = (p: IconProps) => (
  <Svg {...p}>
    <path d="M1.4 8S3.8 3.4 8 3.4 14.6 8 14.6 8 12.2 12.6 8 12.6 1.4 8 1.4 8z" />
    <circle cx="8" cy="8" r="1.8" />
  </Svg>
);

export const IconChat = (p: IconProps) => (
  <Svg {...p}>
    <path d="M2 3.2h12v7.6H8.6L5 13.6v-2.8H2z" />
    <path d="M5 6h6M5 8.2h3.6" />
  </Svg>
);

export const IconSend = (p: IconProps) => (
  <Svg {...p}>
    <path d="M8 13.2V2.8M4.2 6.4L8 2.6l3.8 3.8" />
  </Svg>
);

export const IconSearch = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="7" cy="7" r="4.4" />
    <path d="M10.4 10.4l3.4 3.4" />
  </Svg>
);

export const IconKey = (p: IconProps) => (
  <Svg {...p}>
    <circle cx="4.8" cy="11.2" r="2.6" />
    <path d="M6.8 9.2l6.4-6.4M10.6 5.4l1.7 1.7M8.9 7.1l1.7 1.7" />
  </Svg>
);
