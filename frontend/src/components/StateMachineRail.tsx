import React from "react";
import { Check, Clock, ChevronRight } from "lucide-react";
import { STAGE_ORDER, type AgentStage, type AnalysisRun } from "../types";

interface Props {
  run: AnalysisRun | null;
}

export const StateMachineRail: React.FC<Props> = ({ run }) => {
  return (
    <div className="pipeline-strip" aria-label="Agent State Machine">
      {STAGE_ORDER.map((stage: AgentStage, idx: number) => {
        const isCompleted = run?.completed_stages.includes(stage) ?? false;
        const isCurrent = run?.current_stage === stage;
        const isBlocked =
          isCurrent && stage === "APPROVE" && run?.approval_status === "PENDING";

        let cls = "stage-chip";
        if (isBlocked) cls += " blocked";
        else if (isCompleted) cls += " done";
        else if (isCurrent) cls += " active";

        return (
          <React.Fragment key={stage}>
            <div className={cls} data-stage={stage}>
              {isCompleted ? (
                <Check size={12} strokeWidth={2.5} />
              ) : isBlocked ? (
                <Clock size={12} strokeWidth={2.5} />
              ) : (
                <span>{idx + 1}</span>
              )}
              <span>{stage}</span>
            </div>
            {idx < STAGE_ORDER.length - 1 && (
              <ChevronRight size={13} className="stage-sep" />
            )}
          </React.Fragment>
        );
      })}
    </div>
  );
};
