import type { Action } from "../../protocol/actions";
import type { LeviathanFrame } from "../../protocol/leviathan";
import { CommanderScreen, EmptyState, LeviathanConsole } from "../../ui";
import { useDisplay } from "../settings/display";

export function LeviathanFacility({ data, running, send, onOpenEvolution }: {
  data?: LeviathanFrame;
  running: boolean;
  send: (action: Action) => void;
  onOpenEvolution?: (queenId: string) => void;
}) {
  const { effects, fps } = useDisplay();
  return (
    <CommanderScreen id="kerrigan" dataScreen="facility" raw banner={null}
      backdrop="assets/commanders/background_nebula.png" backdropOpacity={0.55} backdropPosition="50% 60%">
      {data ? (
        <LeviathanConsole data={data} running={running} animate={effects} fps={fps} onOpenEvolution={onOpenEvolution}
          issue={(op, id) => {
            if (!running) send({ action: "facility_buy", token: `kerrigan:${data.revision}:${op}:${id}` });
          }} />
      ) : <EmptyState title="利维坦" text="尚未收到虫群数据，请返回星图后重新进入。" />}
    </CommanderScreen>
  );
}
