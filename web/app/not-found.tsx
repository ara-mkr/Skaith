"use client";

import Link from "next/link";
import { Page, buttonClass } from "@/components/ui";

export default function NotFound() {
  return (
    <Page title="Page not found">
      <p className="mb-4 text-soft">This address does not lead to a page.</p>
      <Link href="/" className={buttonClass("primary")}>
        Go to the desk
      </Link>
    </Page>
  );
}
