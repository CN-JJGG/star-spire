import { useEffect, useRef } from "react";
import type { AbathurFacilityFrame } from "../../protocol/frames";
import { useSession } from "../../session/client";
import { AssemblyRoster, type Plan } from "../../ui/assembly";

type Receipt = { id: string; complete: (problem?: string) => void };

export function AbathurFacility({ frame, onExit }: { frame: AbathurFacilityFrame; onExit: () => void }) {
  const { send } = useSession();
  const pending = useRef<Receipt | null>(null);
  useEffect(() => {
    if (pending.current && frame.receipt === pending.current.id) pending.current.complete(frame.problem);
  }, [frame]);
  useEffect(() => () => pending.current?.complete("已离开编辑器"), []);
  const save = (slot: string, plan: Plan|null) => new Promise<void>((resolve, reject) => {
    const id = crypto.randomUUID();
    const timer = window.setTimeout(() => pending.current?.complete("尚未收到保存确认，请重新进入查看。"), 12000);
    pending.current = { id, complete(problem) {
      window.clearTimeout(timer);
      pending.current = null;
      if (problem) reject(new Error(problem));
      else resolve();
    }};
    send({ action: "abathur_save", slot, plan, receipt: id });
  });
  return <AssemblyRoster workshop={frame.workshop} plans={frame.plans} capacity={frame.capacity} locked={frame.running} onExit={onExit} save={save} />;
}
