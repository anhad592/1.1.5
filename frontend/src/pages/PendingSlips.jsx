import React from "react";
import PendingAlertCard from "@/components/PendingAlertCard";

// Pending (red) slips list for every signed-in user — opened from the bell notification.
export default function PendingSlips() {
  return (
    <div className="space-y-5" data-testid="pending-slips-page">
      <PendingAlertCard listOnly />
    </div>
  );
}
