import { cva, type VariantProps } from "class-variance-authority";
import { clsx, type ClassValue } from "clsx";
import { AlertCircle, Inbox, LoaderCircle, X } from "lucide-react";
import { forwardRef, useEffect, useId, useRef, type ButtonHTMLAttributes, type HTMLAttributes, type ReactNode } from "react";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) { return twMerge(clsx(inputs)); }

const buttonStyles = cva("inline-flex min-h-11 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-45", {
  variants: {
    variant: {
      primary: "bg-pine text-white hover:bg-[#104a3c]",
      secondary: "border border-black/10 bg-white text-ink hover:border-pine/40 hover:bg-mint/40",
      ghost: "text-black/60 hover:bg-black/5 hover:text-ink",
      danger: "bg-[#a43b35] text-white hover:bg-[#87302c]",
      amber: "bg-[#f4e4d3] text-[#82400f] hover:bg-[#ecd3b8]",
    },
    size: { default: "min-h-11", small: "min-h-9 rounded-lg px-3 text-xs", large: "min-h-12 px-6" },
  },
  defaultVariants: { variant: "primary", size: "default" },
});

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonStyles> { loading?: boolean }
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button({ className, variant, size, loading, children, disabled, type = "button", ...props }, ref) {
  return <button ref={ref} type={type} className={cn(buttonStyles({ variant, size }), className)} disabled={disabled || loading} {...props}>
    {loading && <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />}{children}
  </button>;
});

export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) { return <div className={cn("panel", className)} {...props} />; }
export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: string; actions?: ReactNode }) {
  return <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
    <div className="min-w-0">{eyebrow && <div className="mb-2 text-xs font-bold uppercase tracking-[.18em] text-pine">{eyebrow}</div>}
      <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">{title}</h1>
      {description && <p className="mt-2 max-w-3xl text-sm leading-6 text-black/55">{description}</p>}</div>
    {actions && <div className="flex shrink-0 flex-wrap gap-2">{actions}</div>}
  </div>;
}

const statusText: Record<string, string> = {
  active: "启用", disabled: "停用", uploaded: "已上传", mapped: "已映射", queued: "已入队", running: "处理中", completed: "已完成", failed: "失败",
  candidate: "候选", qualified: "已合格", nurturing: "培育中", disqualified: "不合格", draft: "草稿", generating: "生成中", pending_review: "待审批",
  approved: "已批准", rejected: "已驳回", sending: "投递中", sent: "本地已投递", cancelled: "已取消", suppressed: "已抑制", published: "已发布", pending: "待处理",
};
export function Badge({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "green" | "amber" | "red" | "blue" }) {
  const tones = { neutral: "bg-black/6 text-black/65", green: "bg-mint text-pine", amber: "bg-[#faead9] text-[#8a491c]", red: "bg-[#f9e4e1] text-[#92372f]", blue: "bg-[#e2edf7] text-[#315b7c]" };
  return <span className={cn("inline-flex items-center rounded-full px-2.5 py-1 text-xs font-semibold", tones[tone])}>{children}</span>;
}
export function StatusBadge({ status }: { status: string }) {
  const tone = ["sent", "completed", "qualified", "active", "published"].includes(status) ? "green" : ["failed", "rejected", "suppressed", "cancelled", "disqualified"].includes(status) ? "red" : ["pending_review", "queued", "running", "generating"].includes(status) ? "amber" : "neutral";
  return <Badge tone={tone}>{statusText[status] || status}</Badge>;
}
export function Loading({ label = "正在加载数据" }: { label?: string }) { return <div role="status" className="flex min-h-36 items-center justify-center gap-3 text-sm text-black/55"><LoaderCircle className="h-5 w-5 animate-spin" />{label}</div>; }
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) { return <div role="alert" className="flex flex-col items-start gap-3 rounded-2xl border border-red-900/10 bg-red-50 p-5 text-sm text-red-900"><div className="flex gap-2"><AlertCircle className="mt-0.5 h-5 w-5 shrink-0" />{message}</div>{onRetry && <Button variant="secondary" size="small" onClick={onRetry}>重新加载</Button>}</div>; }
export function EmptyState({ title, description, action }: { title: string; description: string; action?: ReactNode }) { return <div className="flex min-h-44 flex-col items-center justify-center gap-3 p-6 text-center"><Inbox className="h-8 w-8 text-black/25" /><div><div className="font-semibold">{title}</div><p className="mt-1 text-sm text-black/50">{description}</p></div>{action}</div>; }
export function Field({ label, htmlFor, hint, children }: { label: string; htmlFor: string; hint?: string; children: ReactNode }) { return <div><label className="label" htmlFor={htmlFor}>{label}</label>{children}{hint && <p className="mt-1.5 text-xs leading-5 text-black/45">{hint}</p>}</div>; }
export function TableRegion({ label, children }: { label: string; children: ReactNode }) { return <div className="table-shell" tabIndex={0} role="region" aria-label={label}>{children}</div>; }

export function Modal({ open, onClose, title, description, children, wide = false }: { open: boolean; onClose: () => void; title: string; description?: string; children: ReactNode; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const pressedOutside = useRef(false);
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);
  const outside = (event: React.PointerEvent<HTMLDialogElement>) => {
    const rect = ref.current!.getBoundingClientRect();
    return event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom;
  };
  return <dialog ref={ref} className={cn("modal-dialog", wide && "sm:!w-[860px]")} aria-labelledby={titleId}
    {...({ closedby: "any" } as any)} onClose={onClose}
    onPointerDown={(event) => { pressedOutside.current = outside(event); }}
    onPointerUp={(event) => { if (event.target === ref.current && pressedOutside.current && outside(event)) ref.current?.close(); }}>
    <div className="flex items-start justify-between gap-4 border-b border-black/6 px-6 py-5">
      <div><h2 id={titleId} className="text-xl font-bold">{title}</h2>{description && <p className="mt-1 text-sm text-black/50">{description}</p>}</div>
      <Button variant="ghost" size="small" aria-label="关闭对话框" onClick={() => ref.current?.close()}><X className="h-5 w-5" /></Button>
    </div>
    <div className="max-h-[70svh] overflow-y-auto px-6 py-5">{children}</div>
  </dialog>;
}
