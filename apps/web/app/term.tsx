"use client";

import { useEffect, useId, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import { glossary } from "./glossary";
import { entryHref } from "./glossary-entries";
import "./term.css";

export default function Term({ term, children }: { term: string; children?: ReactNode }) {
  const description = glossary[term];
  const [position, setPosition] = useState<CSSProperties | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const tooltip = useRef<HTMLSpanElement>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const closeOnClick = useRef(false);
  const skipFocus = useRef(false);
  const details = useRef<HTMLAnchorElement>(null);
  const id = useId();

  function cancelClose() {
    if (timer.current) clearTimeout(timer.current);
  }

  function close() {
    cancelClose();
    setPosition(null);
  }

  function open() {
    cancelClose();
    const rect = trigger.current?.getBoundingClientRect();
    if (!rect) return;
    const width = Math.min(340, window.innerWidth - 24);
    const below = window.innerHeight - rect.bottom >= 180;
    setPosition({
      width,
      left: Math.max(12, Math.min(rect.left, window.innerWidth - width - 12)),
      ...(below
        ? { top: rect.bottom + 8, maxHeight: window.innerHeight - rect.bottom - 20 }
        : { bottom: window.innerHeight - rect.top + 8, maxHeight: rect.top - 20 }),
    });
  }

  function delayedClose() {
    cancelClose();
    timer.current = setTimeout(() => setPosition(null), 160);
  }

  useEffect(() => {
    if (!position) return;
    function dismiss(event: PointerEvent) {
      const target = event.target as Node;
      if (!trigger.current?.contains(target) && !tooltip.current?.contains(target)) {
        setPosition(null);
      }
    }
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        if (tooltip.current?.contains(document.activeElement)) {
          skipFocus.current = true;
          trigger.current?.focus();
        }
        setPosition(null);
      }
    }
    function scrolled(event: Event) {
      if (!tooltip.current?.contains(event.target as Node)) setPosition(null);
    }
    function resized() {
      setPosition(null);
    }
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("keydown", escape);
    document.addEventListener("scroll", scrolled, true);
    window.addEventListener("resize", resized);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("keydown", escape);
      document.removeEventListener("scroll", scrolled, true);
      window.removeEventListener("resize", resized);
    };
  }, [position]);

  useEffect(() => () => {
    if (timer.current) clearTimeout(timer.current);
  }, []);

  if (!description) return <>{children ?? term}</>;
  return <>
    <button ref={trigger} type="button" className="term-trigger"
      aria-label={String(typeof children === "string" ? children : term) + " 용어 설명"}
      aria-describedby={position ? id + "-description" : undefined}
      aria-controls={position ? id : undefined}
      aria-expanded={position !== null}
      aria-haspopup="dialog"
      onMouseEnter={open} onMouseLeave={delayedClose}
      onFocus={() => {
        if (skipFocus.current) skipFocus.current = false;
        else open();
      }}
      onBlur={event => {
        if (!tooltip.current?.contains(event.relatedTarget as Node)) close();
      }}
      onKeyDown={event => {
        if (event.key === "Tab" && !event.shiftKey && position && details.current) {
          event.preventDefault();
          details.current.focus();
        }
      }}
      onPointerDown={(event) => {
        closeOnClick.current = event.pointerType !== "mouse" && position !== null;
      }}
      onClick={() => {
        if (closeOnClick.current) close();
        else open();
        closeOnClick.current = false;
      }}>
      {children ?? term}
    </button>
    {position && createPortal(
      <span ref={tooltip} id={id} role="dialog" aria-label="용어 설명" className="term-tooltip" style={position}
        onBlur={event => {
          if (!tooltip.current?.contains(event.relatedTarget as Node) &&
              event.relatedTarget !== trigger.current) close();
        }}
        onMouseEnter={cancelClose} onMouseLeave={delayedClose}>
        <span id={id + "-description"}>{description}</span>
        {entryHref(term) && <Link ref={details} className="term-details" href={entryHref(term)!}
          onKeyDown={event => {
            if (event.key === "Tab" && event.shiftKey) {
              event.preventDefault();
              trigger.current?.focus();
            }
          }}>자세히 보기 →</Link>}
      </span>, document.body)}
  </>;
}
