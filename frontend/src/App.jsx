import React, { useEffect, useState } from "react";
import { api } from "./api";
import ContractUpload from "./components/ContractUpload";
import CounselReviewGate from "./components/CounselReviewGate";
import MatterSidebar from "./components/MatterSidebar";
import ReportViewer from "./components/ReportViewer";
import WorkflowStepper from "./components/WorkflowStepper";

export default function App() {
  const [matters, setMatters] = useState([]);
  const [selectedMatter, setSelectedMatter] = useState(null);
  const [contracts, setContracts] = useState([]);
  const [workflows, setWorkflows] = useState([]);
  const [runDetail, setRunDetail] = useState(null);
  const [clauses, setClauses] = useState([]);
  const [reportData, setReportData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    loadMatters();
  }, []);

  async function loadMatters() {
    try {
      const list = await api.listMatters();
      setMatters(list);
      if (list.length > 0 && !selectedMatter) {
        selectMatter(list[0]);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function selectMatter(matter) {
    setSelectedMatter(matter);
    setRunDetail(null);
    setClauses([]);
    setReportData(null);
    setError(null);
    try {
      const [cList, wList] = await Promise.all([
        api.listMatterContracts(matter.id),
        api.listWorkflows(matter.id),
      ]);
      setContracts(cList);
      setWorkflows(wList);
      if (wList.length > 0) {
        await loadRun(wList[0].run_id);
      }
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCreateMatter(payload) {
    setError(null);
    const created = await api.createMatter(payload);
    setMatters((prev) => [created, ...prev]);
    await selectMatter(created);
  }

  async function handleUploadContract(payload) {
    setError(null);
    try {
      await api.uploadContract(payload);
      const cList = await api.listMatterContracts(selectedMatter.id);
      setContracts(cList);
    } catch (err) {
      setError(err.message);
    }
  }

  async function loadRun(runId) {
    setError(null);
    const detail = await api.getWorkflowState(runId);
    setRunDetail(detail);
    const cl = await api.getContractClauses(detail.contract_id);
    setClauses(cl);
    if (detail.status === "COMPLETED") {
      try {
        const rpt = await api.getWorkflowReport(runId);
        setReportData(rpt);
      } catch {
        setReportData(null);
      }
    } else {
      setReportData(null);
    }
  }

  async function handleStartWorkflow(contractId) {
    setError(null);
    try {
      const started = await api.startWorkflow({
        matter_id: selectedMatter.id,
        contract_id: contractId,
        playbook_matter_id: "GLOBAL_PLAYBOOK",
      });
      const wList = await api.listWorkflows(selectedMatter.id);
      setWorkflows(wList);
      const cList = await api.listMatterContracts(selectedMatter.id);
      setContracts(cList);
      await loadRun(started.run_id);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleCounselDecision(runId, payload) {
    setError(null);
    try {
      await api.submitCounselDecision(runId, payload);
      const wList = await api.listWorkflows(selectedMatter.id);
      setWorkflows(wList);
      await loadRun(runId);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div>
      <header className="topbar">
        <div>
          <h1>Contract Review & Obligation Management Agent</h1>
          <div className="subtitle">Evidence-Grounded RAG + LangGraph + Human Counsel Gate</div>
        </div>
        <span className="badge badge-info">v1.2 MVP</span>
      </header>

      <div className="layout">
        <MatterSidebar
          matters={matters}
          selectedMatter={selectedMatter}
          onSelect={selectMatter}
          onCreate={handleCreateMatter}
        />

        <main className="main">
          {error && <div className="alert alert-danger">{error}</div>}

          {!selectedMatter ? (
            <div className="card">
              <h2>Welcome</h2>
              <p style={{ color: "var(--text-muted)", margin: 0 }}>
                Select or create a Legal Matter in the left sidebar to upload synthetic contracts
                and run the evidence-grounded AI review workflow.
              </p>
            </div>
          ) : (
            <>
              <ContractUpload
                matter={selectedMatter}
                contracts={contracts}
                workflows={workflows}
                onUpload={handleUploadContract}
                onStartWorkflow={handleStartWorkflow}
                onSelectRun={loadRun}
              />
              <WorkflowStepper runDetail={runDetail} />
              <CounselReviewGate
                runDetail={runDetail}
                clauses={clauses}
                onSubmitDecision={handleCounselDecision}
              />
              <ReportViewer runDetail={runDetail} reportData={reportData} />
            </>
          )}
        </main>
      </div>
    </div>
  );
}
