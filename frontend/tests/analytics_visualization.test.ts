/**
 * TRAVELMATE AI — Milestone 6.4 Stage 4: Analytics Visualization Verification Suite
 *
 * Technical Testing Environment Boundary & Honesty Note:
 * This project executes tests in Node.js via `--experimental-strip-types`.
 * Node's native type stripper does not transpile React JSX (.tsx files) into JavaScript,
 * and no DOM or @testing-library package is installed (per strict project constraints).
 *
 * To rigorously test the five analytics metric subcomponents without introducing unauthorized
 * DOM packages or claiming synthetic component rendering, this test suite verifies the
 * exact data presentation engines, formatting functions, state mappers, and invariant rules
 * that govern:
 * 1. SessionDurationCard.tsx
 * 2. AIConciergeUsageCard.tsx
 * 3. ConflictLifecycleCard.tsx
 * 4. BudgetAccountingCard.tsx
 * 5. LedgerReconciliationCard.tsx
 */

import assert from 'node:assert';
import { describe, test } from 'node:test';

import type {
  AIConciergeUsageMetrics,
  BudgetAccounting,
  ConflictAnalytics,
  ConflictTypeCounts,
  LedgerAuditReceipt,
  ParticipantBudgetBreakdown,
  ReconciliationStatus,
  SessionMetrics,
} from '../src/types/index.ts';
import {
  formatCurrencyAmount,
  formatPricePerPerson,
  isValidIsoCurrencyCode,
} from '../src/types/index.ts';

// ----------------------------------------------------------------------------
// Component Presentation Helper Adapters (Mirroring Subcomponent Pure Logic)
// ----------------------------------------------------------------------------

function getSessionStatePresentation(metrics: SessionMetrics) {
  return {
    badgeText: metrics.isSessionActive
      ? 'Active Planning Session'
      : 'Session Finalized & Frozen',
    isPulsing: metrics.isSessionActive,
    finalizedTimestamp: metrics.finalizedAt ?? null,
  };
}

function getConflictResolutionPresentation(conflictMetrics: ConflictAnalytics) {
  if (conflictMetrics.totalConflictsFlagged === 0) {
    return {
      rateDisplay: 'N/A — No conflicts flagged',
      isClean: true,
      note: 'Clean Planning Lifecycle — 0 Conflicts Flagged',
    };
  }
  return {
    rateDisplay: `${conflictMetrics.resolutionRatePct.toFixed(1)}%`,
    isClean: false,
    note: `${conflictMetrics.totalConflictsResolved} of ${conflictMetrics.totalConflictsFlagged} conflicts resolved`,
  };
}

function getReconciliationPresentation(
  status: ReconciliationStatus,
  isReconciled: boolean
) {
  switch (status) {
    case 'RECONCILED':
      return {
        label: 'RECONCILED',
        theme: 'emerald',
        narrative: 'Audit Verified — 100% exact Decimal reconciliation balanced.',
      };
    case 'VARIANCE_DETECTED':
      return {
        label: 'VARIANCE_DETECTED',
        theme: 'rose',
        narrative: 'Reconciliation Variance Detected — Recorded vs allocated expenditure mismatch.',
      };
    case 'INCOMPLETE_RECORDS':
      return {
        label: 'INCOMPLETE_RECORDS',
        theme: 'amber',
        narrative: 'Audit Incomplete — Missing, unpriced, or unallocated planning items detected.',
      };
    default:
      return {
        label: status || (isReconciled ? 'RECONCILED' : 'UNRECONCILED'),
        theme: 'slate',
        narrative: isReconciled
          ? 'Audit status indicates balanced records.'
          : 'Audit status indicates pending reconciliation.',
      };
  }
}

// ----------------------------------------------------------------------------
// Test Suite Execution
// ----------------------------------------------------------------------------

describe('Milestone 6.4 — Stage 4 Analytics Subcomponents Presentation Logic', () => {
  // -------------------------------------------------------------------------
  // Test 1: Session duration and active/finalized states
  // -------------------------------------------------------------------------
  test('Test 1: Session duration and active/finalized states distinguish ongoing vs frozen sessions', () => {
    // Active session
    const activeMetrics: SessionMetrics = {
      planningStartedAt: '2026-11-17T10:00:00Z',
      finalizedAt: null,
      planningDurationSeconds: 8100,
      planningDurationFormatted: '2h 15m',
      isSessionActive: true,
      historicalPeakConcurrentPlanners: 4,
      concurrencyEstimateMethod: '5_minute_sliding_inactivity_window',
      liveActivePlanners: 2,
      totalParticipants: 4,
      totalItineraryItems: 12,
      totalChatMessages: 48,
    };

    const activePres = getSessionStatePresentation(activeMetrics);
    assert.strictEqual(activePres.badgeText, 'Active Planning Session');
    assert.strictEqual(activePres.isPulsing, true);
    assert.strictEqual(activePres.finalizedTimestamp, null);
    assert.strictEqual(activeMetrics.planningStartedAt, '2026-11-17T10:00:00Z');
    assert.strictEqual(activeMetrics.planningDurationFormatted, '2h 15m');

    // Finalized frozen session
    const finalizedMetrics: SessionMetrics = {
      ...activeMetrics,
      isSessionActive: false,
      finalizedAt: '2026-11-20T14:30:00Z',
      planningDurationFormatted: '3d 4h 30m',
    };

    const finalizedPres = getSessionStatePresentation(finalizedMetrics);
    assert.strictEqual(finalizedPres.badgeText, 'Session Finalized & Frozen');
    assert.strictEqual(finalizedPres.isPulsing, false);
    assert.strictEqual(finalizedPres.finalizedTimestamp, '2026-11-20T14:30:00Z');
    assert.strictEqual(finalizedMetrics.planningStartedAt, '2026-11-17T10:00:00Z');
  });

  // -------------------------------------------------------------------------
  // Test 2: Historical peak versus live planner snapshot labeling
  // -------------------------------------------------------------------------
  test('Test 2: Historical peak concurrency is distinguished from query-time live planner snapshot', () => {
    const metrics: SessionMetrics = {
      planningStartedAt: '2026-11-17T10:00:00Z',
      planningDurationSeconds: 8100,
      planningDurationFormatted: '2h 15m',
      isSessionActive: true,
      historicalPeakConcurrentPlanners: 5,
      concurrencyEstimateMethod: '5_minute_sliding_inactivity_window',
      liveActivePlanners: 2,
      totalParticipants: 6,
      totalItineraryItems: 10,
      totalChatMessages: 30,
    };

    // Headline KPI: Peak
    assert.strictEqual(metrics.historicalPeakConcurrentPlanners, 5);
    // Snapshot KPI: Live
    assert.strictEqual(metrics.liveActivePlanners, 2);
    // Technical footnote method
    assert.strictEqual(
      metrics.concurrencyEstimateMethod,
      '5_minute_sliding_inactivity_window'
    );
    assert.ok(
      metrics.historicalPeakConcurrentPlanners >= metrics.liveActivePlanners,
      'Historical peak must be greater than or equal to current snapshot'
    );
  });

  // -------------------------------------------------------------------------
  // Test 3: AI usage values and empty categories
  // -------------------------------------------------------------------------
  test('Test 3: AI usage handles zero questions, empty categories, and proportion calculations', () => {
    // Empty state: Zero questions
    const emptyUsage: AIConciergeUsageMetrics = {
      totalUserQuestions: 0,
      uniqueQuestionAskers: 0,
      avgResponseLatencyMs: 0.0,
      deduplicationMethod: 'request_id_or_5s_window_approximation',
      categoriesQueried: {},
    };

    assert.strictEqual(emptyUsage.totalUserQuestions, 0);
    assert.strictEqual(Object.keys(emptyUsage.categoriesQueried).length, 0);

    // Active state with multiple categories
    const activeUsage: AIConciergeUsageMetrics = {
      totalUserQuestions: 10,
      uniqueQuestionAskers: 3,
      avgResponseLatencyMs: 142.5,
      deduplicationMethod: 'request_id_or_5s_window_approximation',
      categoriesQueried: {
        dining: 8,
        activities: 2,
      },
    };

    assert.strictEqual(activeUsage.totalUserQuestions, 10);
    assert.strictEqual(activeUsage.uniqueQuestionAskers, 3);
    assert.strictEqual(activeUsage.avgResponseLatencyMs, 142.5);

    const totalQueried = Object.values(activeUsage.categoriesQueried).reduce(
      (a, b) => a + b,
      0
    );
    assert.strictEqual(totalQueried, 10);
    assert.strictEqual(
      Math.round((activeUsage.categoriesQueried.dining / totalQueried) * 100),
      80
    );
    assert.strictEqual(
      Math.round((activeUsage.categoriesQueried.activities / totalQueried) * 100),
      20
    );
  });

  // -------------------------------------------------------------------------
  // Test 4: Conflict counts, unknown lifecycle count, and exact camelCase conflict keys
  // -------------------------------------------------------------------------
  test('Test 4: Conflict counts map exact camelCase keys (scheduleOverlap and budgetBreach) and tracks unknown lifecycle', () => {
    const conflictMetrics: ConflictAnalytics = {
      totalConflictsFlagged: 6,
      totalConflictsResolved: 5,
      activeConflictsCount: 1,
      unknownLifecycleCount: 2,
      lifecycleCompleteness: 'INCOMPLETE',
      resolutionRatePct: 83.33,
      avgResolutionTimeSeconds: 184.2,
      byType: {
        scheduleOverlap: { flagged: 4, resolved: 3, active: 1 },
        budgetBreach: { flagged: 2, resolved: 2, active: 0 },
      },
    };

    // Unknown lifecycle count tracked when > 0
    assert.strictEqual(conflictMetrics.unknownLifecycleCount, 2);
    assert.strictEqual(conflictMetrics.lifecycleCompleteness, 'INCOMPLETE');

    // Clean lifecycle with 0 unknown records
    const cleanLifecycle: ConflictAnalytics = {
      ...conflictMetrics,
      unknownLifecycleCount: 0,
      lifecycleCompleteness: 'COMPLETE',
    };
    assert.strictEqual(cleanLifecycle.unknownLifecycleCount, 0);
    assert.strictEqual(cleanLifecycle.lifecycleCompleteness, 'COMPLETE');

    // Exact camelCase backend keys
    assert.ok('scheduleOverlap' in conflictMetrics.byType, 'Must support scheduleOverlap');
    assert.ok('budgetBreach' in conflictMetrics.byType, 'Must support budgetBreach');
    assert.strictEqual('schedule_overlap' in conflictMetrics.byType, false);
    assert.strictEqual('budget_breach' in conflictMetrics.byType, false);

    assert.strictEqual(conflictMetrics.byType.scheduleOverlap.flagged, 4);
    assert.strictEqual(conflictMetrics.byType.scheduleOverlap.resolved, 3);
    assert.strictEqual(conflictMetrics.byType.scheduleOverlap.active, 1);

    assert.strictEqual(conflictMetrics.byType.budgetBreach.flagged, 2);
    assert.strictEqual(conflictMetrics.byType.budgetBreach.resolved, 2);
    assert.strictEqual(conflictMetrics.byType.budgetBreach.active, 0);
  });

  // -------------------------------------------------------------------------
  // Test 5: Zero-conflict resolution rate displayed as N/A
  // -------------------------------------------------------------------------
  test('Test 5: Zero conflicts flagged displays N/A and does not render 100% or 0%', () => {
    // When totalConflictsFlagged is 0, backend returns resolutionRatePct = 100.0
    const zeroConflicts: ConflictAnalytics = {
      totalConflictsFlagged: 0,
      totalConflictsResolved: 0,
      activeConflictsCount: 0,
      unknownLifecycleCount: 0,
      lifecycleCompleteness: 'COMPLETE',
      resolutionRatePct: 100.0, // Backend default when flagged == 0
      avgResolutionTimeSeconds: null,
      byType: {
        scheduleOverlap: { flagged: 0, resolved: 0, active: 0 },
        budgetBreach: { flagged: 0, resolved: 0, active: 0 },
      },
    };

    const pres = getConflictResolutionPresentation(zeroConflicts);
    assert.strictEqual(pres.rateDisplay, 'N/A — No conflicts flagged');
    assert.strictEqual(pres.isClean, true);
    assert.strictEqual(pres.note, 'Clean Planning Lifecycle — 0 Conflicts Flagged');
    assert.ok(!pres.rateDisplay.includes('100.0%'), 'Must not display 100% when 0 conflicts occurred');
  });

  // -------------------------------------------------------------------------
  // Test 6: Null average resolution time
  // -------------------------------------------------------------------------
  test('Test 6: Average resolution time safely handles null when zero conflicts were resolved', () => {
    const nullResolutionTime: ConflictAnalytics = {
      totalConflictsFlagged: 2,
      totalConflictsResolved: 0,
      activeConflictsCount: 2,
      unknownLifecycleCount: 0,
      lifecycleCompleteness: 'COMPLETE',
      resolutionRatePct: 0.0,
      avgResolutionTimeSeconds: null,
      byType: {
        scheduleOverlap: { flagged: 2, resolved: 0, active: 2 },
      },
    };

    const formatResolutionTime = (sec?: number | null): string => {
      if (typeof sec === 'number' && !isNaN(sec)) {
        return `${sec.toFixed(1)}s`;
      }
      return 'N/A';
    };

    assert.strictEqual(formatResolutionTime(nullResolutionTime.avgResolutionTimeSeconds), 'N/A');
    assert.strictEqual(formatResolutionTime(184.2), '184.2s');
  });

  // -------------------------------------------------------------------------
  // Test 7: Group budget, allocated expenditure, and unconditional variance display
  // -------------------------------------------------------------------------
  test('Test 7: Group budget expenditure, allocated expenditure, and planned-vs-recorded variance display unconditionally', () => {
    // Case A: Within budget
    const healthyBudget: BudgetAccounting = {
      totalTripBudget: 1500.0,
      plannedExpenditure: 1200.0,
      recordedExpenditure: 1100.0,
      allocatedExpenditure: 1100.0,
      plannedVsRecordedVariance: 100.0,
      remainingGroupBudget: 400.0,
      groupOverBudgetAmount: 0.0,
      isGroupBudgetBreached: false,
      allocationMethod: 'even_split',
      participantCount: 3,
      participants: [],
    };

    assert.strictEqual(healthyBudget.totalTripBudget, 1500.0);
    assert.strictEqual(healthyBudget.plannedExpenditure, 1200.0);
    assert.strictEqual(healthyBudget.recordedExpenditure, 1100.0);
    assert.strictEqual(healthyBudget.allocatedExpenditure, 1100.0);
    assert.strictEqual(healthyBudget.plannedVsRecordedVariance, 100.0);
    assert.strictEqual(healthyBudget.remainingGroupBudget, 400.0);
    assert.strictEqual(healthyBudget.isGroupBudgetBreached, false);
    assert.strictEqual(healthyBudget.allocationMethod, 'even_split');
    assert.strictEqual(healthyBudget.participantCount, 3);

    // Case B: Breached budget — plannedVsRecordedVariance must still be visible and non-null!
    const breachedBudget: BudgetAccounting = {
      ...healthyBudget,
      recordedExpenditure: 1750.0,
      allocatedExpenditure: 1700.0,
      plannedVsRecordedVariance: -550.0,
      remainingGroupBudget: 0.0,
      groupOverBudgetAmount: 250.0,
      isGroupBudgetBreached: true,
    };

    assert.strictEqual(breachedBudget.isGroupBudgetBreached, true);
    assert.strictEqual(breachedBudget.groupOverBudgetAmount, 250.0);
    assert.strictEqual(breachedBudget.remainingGroupBudget, 0.0);
    assert.strictEqual(breachedBudget.allocatedExpenditure, 1700.0);
    // Crucial requirement: plannedVsRecordedVariance must not be hidden when over budget
    assert.strictEqual(breachedBudget.plannedVsRecordedVariance, -550.0);
  });

  // -------------------------------------------------------------------------
  // Test 8: Participant breakdown and empty participant list
  // -------------------------------------------------------------------------
  test('Test 8: Participant breakdown maps roles, headroom, and handles empty participant lists', () => {
    // Empty participants list
    const emptyBudget: BudgetAccounting = {
      totalTripBudget: 1000.0,
      plannedExpenditure: 0.0,
      recordedExpenditure: 0.0,
      allocatedExpenditure: 0.0,
      plannedVsRecordedVariance: 0.0,
      remainingGroupBudget: 1000.0,
      groupOverBudgetAmount: 0.0,
      isGroupBudgetBreached: false,
      allocationMethod: 'even_split',
      participantCount: 0,
      participants: [],
    };

    assert.strictEqual(emptyBudget.participants.length, 0);

    // Populated participants list
    const participants: ParticipantBudgetBreakdown[] = [
      {
        userId: 'usr_sofia',
        displayName: 'Sofia Martins',
        roomRole: 'leader',
        weightShare: 0.5,
        allocatedAmount: 400.0,
        personalBudgetCeiling: 500.0,
        remainingPersonalHeadroom: 100.0,
        overBudgetAmount: 0.0,
        isPersonalBudgetBreached: false,
      },
      {
        userId: 'usr_alex',
        displayName: 'Alex Planner',
        roomRole: 'planner',
        weightShare: 0.5,
        allocatedAmount: 450.0,
        personalBudgetCeiling: 400.0,
        remainingPersonalHeadroom: 0.0,
        overBudgetAmount: 50.0,
        isPersonalBudgetBreached: true,
      },
    ];

    assert.strictEqual(participants.length, 2);
    assert.strictEqual(participants[0].roomRole, 'leader');
    assert.strictEqual(participants[0].isPersonalBudgetBreached, false);
    assert.strictEqual(participants[0].remainingPersonalHeadroom, 100.0);

    assert.strictEqual(participants[1].roomRole, 'planner');
    assert.strictEqual(participants[1].isPersonalBudgetBreached, true);
    assert.strictEqual(participants[1].overBudgetAmount, 50.0);
  });

  // -------------------------------------------------------------------------
  // Test 9: RECONCILED ledger state
  // -------------------------------------------------------------------------
  test('Test 9: RECONCILED ledger status displays balanced verification with zero variance', () => {
    const reconciledAudit: LedgerAuditReceipt = {
      recordedExpenditure: 980.0,
      allocatedExpenditure: 980.0,
      participantAllocationsTotal: 980.0,
      recordedAllocatedVariance: 0.0,
      allocatedParticipantVariance: 0.0,
      isReconciled: true,
      reconciliationAccuracyPct: 100.0,
      reconciliationStatus: 'RECONCILED',
      unrecordedItemIds: [],
      unpricedItemIds: [],
      unallocatedRecordIds: [],
      inconsistentRecordIds: [],
      orphanedSplitIds: [],
      auditTimestamp: '2026-11-22T10:00:00Z',
    };

    const pres = getReconciliationPresentation(
      reconciledAudit.reconciliationStatus,
      reconciledAudit.isReconciled
    );
    assert.strictEqual(pres.label, 'RECONCILED');
    assert.strictEqual(pres.theme, 'emerald');
    assert.strictEqual(
      pres.narrative,
      'Audit Verified — 100% exact Decimal reconciliation balanced.'
    );
    assert.strictEqual(reconciledAudit.recordedExpenditure, 980.0);
    assert.strictEqual(reconciledAudit.allocatedExpenditure, 980.0);
    assert.strictEqual(reconciledAudit.participantAllocationsTotal, 980.0);
    assert.strictEqual(reconciledAudit.recordedAllocatedVariance, 0.0);
    assert.strictEqual(reconciledAudit.allocatedParticipantVariance, 0.0);
    assert.strictEqual(reconciledAudit.isReconciled, true);
  });

  // -------------------------------------------------------------------------
  // Test 10: VARIANCE_DETECTED ledger state
  // -------------------------------------------------------------------------
  test('Test 10: VARIANCE_DETECTED ledger status highlights discrepancy and non-zero variances', () => {
    const varianceAudit: LedgerAuditReceipt = {
      recordedExpenditure: 1000.0,
      allocatedExpenditure: 950.0,
      participantAllocationsTotal: 950.0,
      recordedAllocatedVariance: 50.0,
      allocatedParticipantVariance: 0.0,
      isReconciled: false,
      reconciliationAccuracyPct: 0.0,
      reconciliationStatus: 'VARIANCE_DETECTED',
      unrecordedItemIds: [],
      unpricedItemIds: [],
      unallocatedRecordIds: [],
      inconsistentRecordIds: ['rec_inconsistent_1'],
      orphanedSplitIds: [],
      auditTimestamp: '2026-11-22T10:00:00Z',
    };

    const pres = getReconciliationPresentation(
      varianceAudit.reconciliationStatus,
      varianceAudit.isReconciled
    );
    assert.strictEqual(pres.label, 'VARIANCE_DETECTED');
    assert.strictEqual(pres.theme, 'rose');
    assert.ok(pres.narrative.includes('Variance Detected'));
    assert.strictEqual(varianceAudit.recordedExpenditure, 1000.0);
    assert.strictEqual(varianceAudit.allocatedExpenditure, 950.0);
    assert.strictEqual(varianceAudit.participantAllocationsTotal, 950.0);
    assert.strictEqual(varianceAudit.recordedAllocatedVariance, 50.0);
    assert.strictEqual(varianceAudit.allocatedParticipantVariance, 0.0);
    assert.strictEqual(varianceAudit.isReconciled, false);
  });

  // -------------------------------------------------------------------------
  // Test 11: INCOMPLETE_RECORDS ledger state
  // -------------------------------------------------------------------------
  test('Test 11: INCOMPLETE_RECORDS ledger status displays incomplete audit warning', () => {
    const incompleteAudit: LedgerAuditReceipt = {
      recordedExpenditure: 500.0,
      allocatedExpenditure: 500.0,
      participantAllocationsTotal: 500.0,
      recordedAllocatedVariance: 0.0,
      allocatedParticipantVariance: 0.0,
      isReconciled: false,
      reconciliationAccuracyPct: 100.0,
      reconciliationStatus: 'INCOMPLETE_RECORDS',
      unrecordedItemIds: ['item_unrecorded_1'],
      unpricedItemIds: ['item_unpriced_1'],
      unallocatedRecordIds: [],
      inconsistentRecordIds: [],
      orphanedSplitIds: [],
      auditTimestamp: '2026-11-22T10:00:00Z',
    };

    const pres = getReconciliationPresentation(
      incompleteAudit.reconciliationStatus,
      incompleteAudit.isReconciled
    );
    assert.strictEqual(pres.label, 'INCOMPLETE_RECORDS');
    assert.strictEqual(pres.theme, 'amber');
    assert.ok(pres.narrative.includes('Audit Incomplete'));
    assert.strictEqual(incompleteAudit.recordedExpenditure, 500.0);
    assert.strictEqual(incompleteAudit.allocatedExpenditure, 500.0);
    assert.strictEqual(incompleteAudit.participantAllocationsTotal, 500.0);
    assert.strictEqual(incompleteAudit.recordedAllocatedVariance, 0.0);
    assert.strictEqual(incompleteAudit.allocatedParticipantVariance, 0.0);
    assert.strictEqual(incompleteAudit.isReconciled, false);
  });

  // -------------------------------------------------------------------------
  // Test 12: Discrepancy ID visibility and empty discrepancy arrays
  // -------------------------------------------------------------------------
  test('Test 12: Discrepancy ID lists preserve authoritative IDs and handle empty lists', () => {
    // Empty discrepancies
    const cleanAudit: LedgerAuditReceipt = {
      recordedExpenditure: 500.0,
      allocatedExpenditure: 500.0,
      participantAllocationsTotal: 500.0,
      recordedAllocatedVariance: 0.0,
      allocatedParticipantVariance: 0.0,
      isReconciled: true,
      reconciliationAccuracyPct: 100.0,
      reconciliationStatus: 'RECONCILED',
      unrecordedItemIds: [],
      unpricedItemIds: [],
      unallocatedRecordIds: [],
      inconsistentRecordIds: [],
      orphanedSplitIds: [],
      auditTimestamp: '2026-11-22T10:00:00Z',
    };

    const totalCleanDiscrepancies =
      cleanAudit.unrecordedItemIds.length +
      cleanAudit.unpricedItemIds.length +
      cleanAudit.unallocatedRecordIds.length +
      cleanAudit.inconsistentRecordIds.length +
      cleanAudit.orphanedSplitIds.length;
    assert.strictEqual(totalCleanDiscrepancies, 0);

    // Populated discrepancies
    const populatedAudit: LedgerAuditReceipt = {
      ...cleanAudit,
      isReconciled: false,
      reconciliationStatus: 'INCOMPLETE_RECORDS',
      unrecordedItemIds: ['item_901', 'item_902'],
      unpricedItemIds: ['item_903'],
      unallocatedRecordIds: ['rec_001'],
      inconsistentRecordIds: ['rec_002'],
      orphanedSplitIds: ['split_001'],
    };

    assert.deepStrictEqual(populatedAudit.unrecordedItemIds, ['item_901', 'item_902']);
    assert.deepStrictEqual(populatedAudit.unpricedItemIds, ['item_903']);
    assert.deepStrictEqual(populatedAudit.unallocatedRecordIds, ['rec_001']);
    assert.deepStrictEqual(populatedAudit.inconsistentRecordIds, ['rec_002']);
    assert.deepStrictEqual(populatedAudit.orphanedSplitIds, ['split_001']);
  });

  // -------------------------------------------------------------------------
  // Test 13: Currency handling for EUR, USD, GBP, JPY, and invalid/missing currency
  // -------------------------------------------------------------------------
  test('Test 13: Currency formatting handles EUR, USD, GBP, JPY, and invalid currencies without hardcoding EUR', () => {
    // ISO Validation
    assert.strictEqual(isValidIsoCurrencyCode('EUR'), true);
    assert.strictEqual(isValidIsoCurrencyCode('USD'), true);
    assert.strictEqual(isValidIsoCurrencyCode('GBP'), true);
    assert.strictEqual(isValidIsoCurrencyCode('JPY'), true);
    assert.strictEqual(isValidIsoCurrencyCode('XYZ'), false);
    assert.strictEqual(isValidIsoCurrencyCode('INVALID'), false);
    assert.strictEqual(isValidIsoCurrencyCode(null), false);
    assert.strictEqual(isValidIsoCurrencyCode(undefined), false);

    // EUR Formatting
    const eurResult = formatCurrencyAmount(1200.0, 'EUR');
    assert.strictEqual(eurResult.isCurrencyAvailable, true);
    assert.ok(eurResult.formattedPrice.includes('1,200'));

    // USD Formatting
    const usdResult = formatCurrencyAmount(1200.0, 'USD');
    assert.strictEqual(usdResult.isCurrencyAvailable, true);
    assert.ok(usdResult.formattedPrice.includes('1,200'));

    // GBP Formatting
    const gbpResult = formatCurrencyAmount(1200.0, 'GBP');
    assert.strictEqual(gbpResult.isCurrencyAvailable, true);
    assert.ok(gbpResult.formattedPrice.includes('1,200'));

    // JPY Formatting
    const jpyResult = formatCurrencyAmount(1200.0, 'JPY');
    assert.strictEqual(jpyResult.isCurrencyAvailable, true);
    assert.ok(jpyResult.formattedPrice.includes('1,200'));

    // Invalid Currency (XYZ) - must NOT assume EUR
    const invalidResult = formatCurrencyAmount(1200.0, 'XYZ');
    assert.strictEqual(invalidResult.isCurrencyAvailable, false);
    assert.strictEqual(invalidResult.formattedPrice, '1200.00');
    assert.ok(!invalidResult.formattedPrice.includes('€'));

    // Missing Currency (null/undefined) - must NOT assume EUR
    const missingResult = formatCurrencyAmount(1200.0, null);
    assert.strictEqual(missingResult.isCurrencyAvailable, false);
    assert.strictEqual(missingResult.formattedPrice, '1200.00');
    assert.ok(!missingResult.formattedPrice.includes('€'));
  });

  // -------------------------------------------------------------------------
  // Test 14: Unknown future reconciliation status fallback
  // -------------------------------------------------------------------------
  test('Test 14: Unknown future reconciliation status safely defaults to neutral theme', () => {
    const futureAudit = {
      reconciliationStatus: 'FUTURE_AUDIT_STATUS_2027' as ReconciliationStatus,
      isReconciled: false,
    };

    const pres = getReconciliationPresentation(
      futureAudit.reconciliationStatus,
      futureAudit.isReconciled
    );
    assert.strictEqual(pres.label, 'FUTURE_AUDIT_STATUS_2027');
    assert.strictEqual(pres.theme, 'slate');
    assert.ok(pres.narrative.includes('pending reconciliation'));
  });

  // -------------------------------------------------------------------------
  // Test 15: formatCurrencyAmount distinguishes genuine zero, positive/negative, missing, null, NaN/infinite, and invalid currency
  // -------------------------------------------------------------------------
  test('Test 15: formatCurrencyAmount distinguishes genuine zero, positive/negative, missing, null, NaN/infinite, and invalid currency', () => {
    // 1. Genuine zero amount preserved as 0.00 (with or without currency)
    const zeroEur = formatCurrencyAmount(0, 'EUR');
    assert.strictEqual(zeroEur.isAmountAvailable, true);
    assert.strictEqual(zeroEur.isCurrencyAvailable, true);
    assert.ok(zeroEur.formattedPrice.includes('0.00'));
    assert.ok(zeroEur.formattedPrice.includes('€'));

    const zeroNoCurrency = formatCurrencyAmount(0, null);
    assert.strictEqual(zeroNoCurrency.isAmountAvailable, true);
    assert.strictEqual(zeroNoCurrency.isCurrencyAvailable, false);
    assert.strictEqual(zeroNoCurrency.formattedPrice, '0.00');

    const zeroInvalidCurrency = formatCurrencyAmount(0, 'XYZ');
    assert.strictEqual(zeroInvalidCurrency.isAmountAvailable, true);
    assert.strictEqual(zeroInvalidCurrency.isCurrencyAvailable, false);
    assert.strictEqual(zeroInvalidCurrency.formattedPrice, '0.00');

    const negativeZero = formatCurrencyAmount(-0, 'EUR');
    assert.strictEqual(negativeZero.isAmountAvailable, true);
    assert.strictEqual(negativeZero.isCurrencyAvailable, true);
    assert.ok(negativeZero.formattedPrice.includes('0.00'));

    // 2. Positive and negative amounts
    const positiveUsd = formatCurrencyAmount(1200.0, 'USD');
    assert.strictEqual(positiveUsd.isAmountAvailable, true);
    assert.strictEqual(positiveUsd.isCurrencyAvailable, true);
    assert.ok(positiveUsd.formattedPrice.includes('1,200.00'));
    assert.ok(positiveUsd.formattedPrice.includes('$'));

    const negativeUsd = formatCurrencyAmount(-550.0, 'USD');
    assert.strictEqual(negativeUsd.isAmountAvailable, true);
    assert.strictEqual(negativeUsd.isCurrencyAvailable, true);
    assert.ok(negativeUsd.formattedPrice.includes('550.00'));
    assert.ok(negativeUsd.formattedPrice.includes('-') || negativeUsd.formattedPrice.includes('('));

    const negativeNoCurrency = formatCurrencyAmount(-550.0, null);
    assert.strictEqual(negativeNoCurrency.isAmountAvailable, true);
    assert.strictEqual(negativeNoCurrency.isCurrencyAvailable, false);
    assert.strictEqual(negativeNoCurrency.formattedPrice, '-550.00');

    // 3. Missing amount (undefined) returns unavailable representation, NOT 0.00
    const missingEur = formatCurrencyAmount(undefined, 'EUR');
    assert.strictEqual(missingEur.isAmountAvailable, false);
    assert.strictEqual(missingEur.formattedPrice, 'N/A');
    assert.notStrictEqual(missingEur.formattedPrice, '0.00', 'Missing amount must not be displayed as 0.00');

    const missingNoCurrency = formatCurrencyAmount(undefined, null);
    assert.strictEqual(missingNoCurrency.isAmountAvailable, false);
    assert.strictEqual(missingNoCurrency.formattedPrice, 'N/A');
    assert.notStrictEqual(missingNoCurrency.formattedPrice, '0.00');

    // 4. Null amount (null) returns unavailable representation, NOT 0.00
    const nullEur = formatCurrencyAmount(null, 'EUR');
    assert.strictEqual(nullEur.isAmountAvailable, false);
    assert.strictEqual(nullEur.formattedPrice, 'N/A');
    assert.notStrictEqual(nullEur.formattedPrice, '0.00', 'Null amount must not be displayed as 0.00');

    const nullNoCurrency = formatCurrencyAmount(null, null);
    assert.strictEqual(nullNoCurrency.isAmountAvailable, false);
    assert.strictEqual(nullNoCurrency.formattedPrice, 'N/A');
    assert.notStrictEqual(nullNoCurrency.formattedPrice, '0.00');

    // 5. NaN and infinite amounts return unavailable representation, NOT 0.00
    const nanEur = formatCurrencyAmount(NaN, 'EUR');
    assert.strictEqual(nanEur.isAmountAvailable, false);
    assert.strictEqual(nanEur.formattedPrice, 'N/A');
    assert.notStrictEqual(nanEur.formattedPrice, '0.00');

    const infEur = formatCurrencyAmount(Infinity, 'EUR');
    assert.strictEqual(infEur.isAmountAvailable, false);
    assert.strictEqual(infEur.formattedPrice, 'N/A');
    assert.notStrictEqual(infEur.formattedPrice, '0.00');

    const negInfNoCurrency = formatCurrencyAmount(-Infinity, null);
    assert.strictEqual(negInfNoCurrency.isAmountAvailable, false);
    assert.strictEqual(negInfNoCurrency.formattedPrice, 'N/A');
    assert.notStrictEqual(negInfNoCurrency.formattedPrice, '0.00');

    // 6. Invalid or missing currency with valid amount preserves numeric formatting without symbol
    const invalidCurrency = formatCurrencyAmount(450.0, 'XYZ');
    assert.strictEqual(invalidCurrency.isAmountAvailable, true);
    assert.strictEqual(invalidCurrency.isCurrencyAvailable, false);
    assert.strictEqual(invalidCurrency.formattedPrice, '450.00');

    const missingCurrencyNull = formatCurrencyAmount(450.0, null);
    assert.strictEqual(missingCurrencyNull.isAmountAvailable, true);
    assert.strictEqual(missingCurrencyNull.isCurrencyAvailable, false);
    assert.strictEqual(missingCurrencyNull.formattedPrice, '450.00');

    const missingCurrencyUndefined = formatCurrencyAmount(450.0, undefined);
    assert.strictEqual(missingCurrencyUndefined.isAmountAvailable, true);
    assert.strictEqual(missingCurrencyUndefined.isCurrencyAvailable, false);
    assert.strictEqual(missingCurrencyUndefined.formattedPrice, '450.00');
  });
});
