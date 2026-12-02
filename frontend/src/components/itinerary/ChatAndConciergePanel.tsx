/**
 * TRAVELMATE AI — Live Group Chat & Grounded AI Concierge Panel
 *
 * Replaces the static right-rail placeholder in WarRoomPage.tsx with:
 * 1. Grounded AI Concierge Q&A wired to POST /api/v1/trips/{tripId}/ai/ask
 *    - Displays actual backend answers, explicit sourceEvents citations,
 *      grounded venue source cards, applied hard constraints, and honest
 *      fallback / clarification / zero-match indicators.
 * 2. Real-Time Group Chat wired to GET/POST /api/v1/trips/{tripId}/chat
 *    and the shared War Room WebSocket (trip.chat.message, trip.ai.suggestion,
 *    and trip.sync.state recentChat catch-up) with deterministic deduplication.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  BookOpen,
  Bot,
  ChevronDown,
  ChevronUp,
  Clock,
  Info,
  Loader2,
  MapPin,
  MessageSquare,
  RefreshCw,
  Send,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Star,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { useAuth } from '../../context/AuthContext';
import { apiClient, ApiClientError } from '../../services/api';
import {
  aiSuggestionPayloadToChatMessage,
  classifyConciergeSynthesisMode,
  extractCitationsFromChatMessage,
  generateClientMessageId,
  MAX_MESSAGE_LENGTH,
  mergeChatMessages,
  validateChatMessageDraft,
  validateConciergeQuestionDraft,
} from '../../services/chatConcierge';
import type {
  AIConciergeAskRequest,
  AIConciergeAskResponse,
  AISuggestionWsPayload,
  ChatMessageResponse,
  ConciergeCategory,
} from '../../types';

export interface ChatAndConciergePanelProps {
  tripId: string;
  destination: string;
  isConnected: boolean;
  connectionError: string | null;
  incomingChatMessage: ChatMessageResponse | null;
  incomingAiSuggestion: AISuggestionWsPayload | null;
  syncedRecentChat: ChatMessageResponse[] | null;
}

interface ConciergeExchange {
  id: string;
  question: string;
  response: AIConciergeAskResponse;
  askedBy?: string;
}

const CONCIERGE_CATEGORIES: Array<{ value: '' | ConciergeCategory; label: string }> = [
  { value: '', label: 'Any Category' },
  { value: 'dinner', label: 'Dinner' },
  { value: 'lunch', label: 'Lunch' },
  { value: 'breakfast', label: 'Breakfast' },
  { value: 'tour', label: 'Tour' },
  { value: 'activity', label: 'Activity' },
  { value: 'lodging', label: 'Lodging' },
  { value: 'transit', label: 'Transit' },
];

const SAMPLE_PROMPTS = [
  'Suggest a vegetarian dinner spot under 25 EUR',
  'Best rated tour or cultural activity under 30 EUR',
  'Affordable lunch option with gluten-free food',
];

function formatMessageTime(iso?: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

function formatErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) {
    if (err.code === 'USER_MUTED') {
      return err.message || 'You are muted in this Trip Room and cannot send messages.';
    }
    if (err.status === 401) {
      return 'Your session has expired. Please sign in again.';
    }
    if (err.status === 403) {
      return err.message || 'You do not have permission to access this Trip Room.';
    }
    return err.message || fallback;
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return fallback;
}

export const ChatAndConciergePanel: React.FC<ChatAndConciergePanelProps> = ({
  tripId,
  destination,
  isConnected,
  connectionError,
  incomingChatMessage,
  incomingAiSuggestion,
  syncedRecentChat,
}) => {
  const { user } = useAuth();
  const [activeTab, setActiveTab] = useState<'concierge' | 'chat'>('concierge');

  // --------------------------------------------------------------------------
  // Group Chat State
  // --------------------------------------------------------------------------
  const [messages, setMessages] = useState<ChatMessageResponse[]>([]);
  const [isLoadingChat, setIsLoadingChat] = useState<boolean>(true);
  const [chatError, setChatError] = useState<string | null>(null);
  const [sendError, setSendError] = useState<string | null>(null);
  const [draftMessage, setDraftMessage] = useState<string>('');
  const [isSendingChat, setIsSendingChat] = useState<boolean>(false);
  const [unreadChatCount, setUnreadChatCount] = useState<number>(0);

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const activeTabRef = useRef<'concierge' | 'chat'>(activeTab);
  activeTabRef.current = activeTab;

  // --------------------------------------------------------------------------
  // Grounded AI Concierge State
  // --------------------------------------------------------------------------
  const [question, setQuestion] = useState<string>('');
  const [showFilters, setShowFilters] = useState<boolean>(false);
  const [selectedCategory, setSelectedCategory] = useState<'' | ConciergeCategory>('');
  const [maxBudgetEur, setMaxBudgetEur] = useState<string>('');
  const [isAskingAi, setIsAskingAi] = useState<boolean>(false);
  const [aiError, setAiError] = useState<string | null>(null);
  const [exchanges, setExchanges] = useState<ConciergeExchange[]>([]);
  const [expandedRejectionsId, setExpandedRejectionsId] = useState<string | null>(null);

  // --------------------------------------------------------------------------
  // Load persisted chat history on tripId change
  // --------------------------------------------------------------------------
  const loadChatHistory = useCallback(async () => {
    if (!tripId) return;
    setIsLoadingChat(true);
    setChatError(null);
    try {
      const history = await apiClient.getChatHistory(tripId, 50, 0);
      setMessages((prev) => mergeChatMessages(prev, history.messages || []));
    } catch (err) {
      setChatError(formatErrorMessage(err, 'Failed to load group chat history.'));
    } finally {
      setIsLoadingChat(false);
    }
  }, [tripId]);

  useEffect(() => {
    // Reset per-trip state when switching rooms
    setMessages([]);
    setExchanges([]);
    setUnreadChatCount(0);
    setChatError(null);
    setSendError(null);
    setAiError(null);
    setDraftMessage('');
    setQuestion('');
    loadChatHistory();
  }, [tripId, loadChatHistory]);

  // --------------------------------------------------------------------------
  // Real-time WebSocket message & AI suggestion ingestion (deduplicated)
  // --------------------------------------------------------------------------
  useEffect(() => {
    if (!incomingChatMessage || incomingChatMessage.tripId !== tripId) return;
    setMessages((prev) => {
      const merged = mergeChatMessages(prev, [incomingChatMessage]);
      if (merged.length > prev.length && activeTabRef.current !== 'chat') {
        setUnreadChatCount((c) => c + 1);
      }
      return merged;
    });
  }, [incomingChatMessage, tripId]);

  useEffect(() => {
    if (!incomingAiSuggestion) return;
    const chatEntry = aiSuggestionPayloadToChatMessage(incomingAiSuggestion, tripId);
    if (chatEntry) {
      setMessages((prev) => mergeChatMessages(prev, [chatEntry]));
    }
    const exchangeId =
      incomingAiSuggestion.messageId || `ws_ai_${incomingAiSuggestion.generatedAt}`;
    setExchanges((prev) => {
      if (prev.some((ex) => ex.id === exchangeId)) return prev;
      return [
        {
          id: exchangeId,
          question: incomingAiSuggestion.question || 'Trip Concierge Request',
          response: incomingAiSuggestion,
          askedBy: incomingAiSuggestion.askedByDisplayName,
        },
        ...prev,
      ];
    });
  }, [incomingAiSuggestion, tripId]);

  useEffect(() => {
    if (!syncedRecentChat || syncedRecentChat.length === 0) return;
    setMessages((prev) => mergeChatMessages(prev, syncedRecentChat));
  }, [syncedRecentChat]);

  // Clear unread indicator when switching to Group Chat tab
  useEffect(() => {
    if (activeTab === 'chat') {
      setUnreadChatCount(0);
      chatEndRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' });
    }
  }, [activeTab, messages.length]);

  // --------------------------------------------------------------------------
  // Send Group Chat Message (REST POST with clientMessageId + WS broadcast)
  // --------------------------------------------------------------------------
  const handleSendChat = async (e: React.FormEvent) => {
    e.preventDefault();
    setSendError(null);

    const validation = validateChatMessageDraft(draftMessage);
    if (!validation.valid) {
      setSendError(validation.error || 'Please enter a valid message.');
      return;
    }

    setIsSendingChat(true);
    const clientMessageId = generateClientMessageId();
    try {
      const sent = await apiClient.sendChatMessage(tripId, {
        body: validation.trimmed,
        clientMessageId,
      });
      setMessages((prev) => mergeChatMessages(prev, [sent]));
      setDraftMessage('');
    } catch (err) {
      setSendError(formatErrorMessage(err, 'Failed to send chat message.'));
    } finally {
      setIsSendingChat(false);
    }
  };

  // --------------------------------------------------------------------------
  // Ask Grounded AI Concierge (POST /api/v1/trips/{tripId}/ai/ask)
  // --------------------------------------------------------------------------
  const handleAskConcierge = async (e: React.FormEvent) => {
    e.preventDefault();
    setAiError(null);

    const validation = validateConciergeQuestionDraft(question);
    if (!validation.valid) {
      setAiError(validation.error || 'Please enter a question.');
      return;
    }

    const payload: AIConciergeAskRequest = {
      question: validation.trimmed,
    };

    if (selectedCategory) {
      payload.category = selectedCategory;
    }

    if (maxBudgetEur.trim() !== '') {
      const parsedBudget = Number(maxBudgetEur.trim());
      if (!Number.isFinite(parsedBudget) || parsedBudget <= 0) {
        setAiError('Max budget override must be a positive EUR amount.');
        return;
      }
      payload.budgetCeilingOverride = parsedBudget;
      payload.currency = 'EUR';
    }

    setIsAskingAi(true);
    try {
      const res = await apiClient.askAiConcierge(tripId, payload);
      const exchangeId = res.messageId || `rest_ai_${res.generatedAt}_${Date.now()}`;
      setExchanges((prev) => {
        if (prev.some((ex) => ex.id === exchangeId)) return prev;
        return [
          {
            id: exchangeId,
            question: validation.trimmed,
            response: res,
            askedBy: user?.displayName,
          },
          ...prev,
        ];
      });
      // Mirror persisted ai_answer into shared chat timeline (deduplicated by messageId)
      const chatMirror = aiSuggestionPayloadToChatMessage(
        {
          ...res,
          question: validation.trimmed,
          askedByUserId: user?.id,
          askedByDisplayName: user?.displayName,
        },
        tripId
      );
      if (chatMirror) {
        setMessages((prev) => mergeChatMessages(prev, [chatMirror]));
      }
      setQuestion('');
    } catch (err) {
      setAiError(formatErrorMessage(err, 'Failed to reach AI Concierge.'));
    } finally {
      setIsAskingAi(false);
    }
  };

  return (
    <section
      data-testid="chat-concierge-panel"
      className="rounded-2xl border border-slate-800 bg-slate-900/70 shadow-xl overflow-hidden min-w-0 max-w-full flex flex-col"
    >
      {/* Header & Accessible Tab Switcher */}
      <div className="border-b border-slate-800 p-3.5 sm:p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2 min-w-0">
          <div className="flex items-center gap-2 min-w-0">
            {activeTab === 'concierge' ? (
              <Sparkles className="h-4 w-4 text-sky-400 shrink-0" />
            ) : (
              <MessageSquare className="h-4 w-4 text-brand-400 shrink-0" />
            )}
            <h3 className="text-sm font-bold text-white truncate">
              {activeTab === 'concierge' ? 'Grounded AI Concierge' : 'Group Chat'}
            </h3>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            <span
              data-testid="chat-ws-status"
              className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                isConnected
                  ? 'border border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                  : 'border border-amber-500/30 bg-amber-500/10 text-amber-400'
              }`}
              title={connectionError || (isConnected ? 'WebSocket live' : 'Reconnecting...')}
            >
              {isConnected ? <Wifi className="h-2.5 w-2.5" /> : <WifiOff className="h-2.5 w-2.5" />}
              <span>{isConnected ? 'Live' : 'Reconnecting'}</span>
            </span>
          </div>
        </div>

        {/* 2-Tab Navigation */}
        <div
          role="tablist"
          aria-label="War Room Communication and AI Tools"
          className="grid grid-cols-2 gap-1.5 rounded-xl bg-slate-950/80 p-1 border border-slate-800/80"
        >
          <button
            type="button"
            role="tab"
            id="tab-ai-concierge"
            data-testid="tab-ai-concierge"
            aria-selected={activeTab === 'concierge'}
            aria-controls="panel-ai-concierge"
            onClick={() => setActiveTab('concierge')}
            className={`flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
              activeTab === 'concierge'
                ? 'bg-sky-500/20 text-sky-200 border border-sky-500/40 shadow-sm'
                : 'text-slate-400 hover:text-white hover:bg-slate-900'
            }`}
          >
            <Bot className="h-3.5 w-3.5 shrink-0" />
            <span>AI Concierge</span>
          </button>
          <button
            type="button"
            role="tab"
            id="tab-group-chat"
            data-testid="tab-group-chat"
            aria-selected={activeTab === 'chat'}
            aria-controls="panel-group-chat"
            onClick={() => setActiveTab('chat')}
            className={`flex items-center justify-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
              activeTab === 'chat'
                ? 'bg-brand-500/20 text-brand-200 border border-brand-500/40 shadow-sm'
                : 'text-slate-400 hover:text-white hover:bg-slate-900'
            }`}
          >
            <MessageSquare className="h-3.5 w-3.5 shrink-0" />
            <span>Group Chat</span>
            {unreadChatCount > 0 && (
              <span
                data-testid="chat-unread-badge"
                className="ml-0.5 rounded-full bg-brand-600 px-1.5 py-0.2 text-[10px] font-bold text-white"
              >
                {unreadChatCount}
              </span>
            )}
          </button>
        </div>
      </div>

      {/* ==================================================================== */}
      {/* TAB 1: GROUNDED AI CONCIERGE PANEL                                   */}
      {/* ==================================================================== */}
      {activeTab === 'concierge' && (
        <div
          id="panel-ai-concierge"
          role="tabpanel"
          aria-labelledby="tab-ai-concierge"
          data-testid="concierge-panel-body"
          className="p-3.5 sm:p-4 space-y-3.5 min-w-0 max-w-full"
        >
          <p className="text-[11px] text-slate-400 leading-relaxed">
            Ask constraint-bound questions for <span className="text-slate-200 font-medium">{destination}</span>.
            Answers are strictly grounded in catalog venues with explicit source citations.
          </p>

          {/* Question Form */}
          <form onSubmit={handleAskConcierge} className="space-y-2.5">
            <div className="space-y-1.5">
              <label htmlFor="concierge-question-input" className="sr-only">
                Ask the AI Concierge
              </label>
              <textarea
                id="concierge-question-input"
                data-testid="concierge-question-input"
                rows={2}
                maxLength={MAX_MESSAGE_LENGTH}
                value={question}
                onChange={(e) => {
                  setQuestion(e.target.value);
                  if (aiError) setAiError(null);
                }}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    if (!isAskingAi && question.trim()) {
                      void handleAskConcierge(e);
                    }
                  }
                }}
                placeholder="e.g. Suggest a vegetarian dinner under 25 EUR near our tour..."
                disabled={isAskingAi}
                className="w-full rounded-xl border border-slate-800 bg-slate-950/90 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-sky-500 focus:outline-none focus:ring-1 focus:ring-sky-500 disabled:opacity-50 resize-none"
              />

              {/* Optional Constraint Filters Toggle */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  data-testid="concierge-toggle-filters-btn"
                  onClick={() => setShowFilters((s) => !s)}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-400 hover:text-slate-200 transition"
                >
                  <SlidersHorizontal className="h-3 w-3" />
                  <span>{showFilters ? 'Hide Filters' : 'Optional Filters'}</span>
                  {showFilters ? (
                    <ChevronUp className="h-3 w-3" />
                  ) : (
                    <ChevronDown className="h-3 w-3" />
                  )}
                </button>

                <button
                  type="submit"
                  data-testid="concierge-submit-btn"
                  disabled={isAskingAi || !question.trim()}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-sky-600 px-3.5 py-1.5 text-xs font-semibold text-white shadow-sm hover:bg-sky-500 disabled:opacity-50 transition"
                >
                  {isAskingAi ? (
                    <>
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      <span>Checking Constraints...</span>
                    </>
                  ) : (
                    <>
                      <Sparkles className="h-3.5 w-3.5" />
                      <span>Ask Concierge</span>
                    </>
                  )}
                </button>
              </div>

              {showFilters && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 rounded-xl border border-slate-800 bg-slate-950/60 p-2.5">
                  <div>
                    <label
                      htmlFor="concierge-category-select"
                      className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
                    >
                      Category
                    </label>
                    <select
                      id="concierge-category-select"
                      data-testid="concierge-category-select"
                      value={selectedCategory}
                      onChange={(e) => setSelectedCategory(e.target.value as '' | ConciergeCategory)}
                      className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2 py-1.5 text-xs text-slate-200 focus:border-sky-500 focus:outline-none"
                    >
                      {CONCIERGE_CATEGORIES.map((cat) => (
                        <option key={cat.value || 'any'} value={cat.value}>
                          {cat.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label
                      htmlFor="concierge-budget-input"
                      className="block text-[10px] font-semibold uppercase tracking-wider text-slate-400 mb-1"
                    >
                      Max Budget (EUR)
                    </label>
                    <input
                      id="concierge-budget-input"
                      data-testid="concierge-budget-input"
                      type="number"
                      min="1"
                      step="1"
                      value={maxBudgetEur}
                      onChange={(e) => setMaxBudgetEur(e.target.value)}
                      placeholder="e.g. 25"
                      className="w-full rounded-lg border border-slate-800 bg-slate-900 px-2 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:border-sky-500 focus:outline-none"
                    />
                  </div>
                </div>
              )}
            </div>
          </form>

          {/* AI Error Banner */}
          {aiError && (
            <div
              role="alert"
              data-testid="concierge-error-banner"
              className="flex items-start justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-200"
            >
              <div className="flex items-start gap-2 min-w-0">
                <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
                <span className="break-words">{aiError}</span>
              </div>
              <button
                type="button"
                onClick={() => setAiError(null)}
                aria-label="Dismiss error"
                className="text-rose-300 hover:text-white shrink-0 px-1"
              >
                ×
              </button>
            </div>
          )}

          {/* Empty State / Sample Prompts */}
          {exchanges.length === 0 && !isAskingAi && (
            <div
              data-testid="concierge-empty-state"
              className="rounded-xl border border-dashed border-slate-800 bg-slate-950/40 p-3.5 space-y-2.5"
            >
              <div className="flex items-center gap-2 text-xs font-semibold text-slate-300">
                <BookOpen className="h-3.5 w-3.5 text-sky-400" />
                <span>Try a constraint-grounded question</span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {SAMPLE_PROMPTS.map((prompt) => (
                  <button
                    key={prompt}
                    type="button"
                    onClick={() => setQuestion(prompt)}
                    className="rounded-lg border border-slate-800 bg-slate-900/80 px-2.5 py-1 text-left text-[11px] text-slate-300 hover:border-sky-500/40 hover:text-sky-200 transition"
                  >
                    {prompt}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Grounded AI Response Feed */}
          {exchanges.length > 0 && (
            <div
              data-testid="concierge-results-list"
              className="space-y-3 max-h-[460px] overflow-y-auto pr-0.5"
            >
              {exchanges.map((ex) => {
                const res = ex.response;
                const synthMode = classifyConciergeSynthesisMode(res);
                const hasSources =
                  (res.sourceEvents && res.sourceEvents.length > 0) ||
                  (res.sources && res.sources.length > 0);
                const isRejectionsOpen = expandedRejectionsId === ex.id;

                return (
                  <article
                    key={ex.id}
                    data-testid={`concierge-response-${ex.id}`}
                    className="rounded-xl border border-slate-800 bg-slate-950/75 p-3 space-y-2.5 min-w-0"
                  >
                    {/* Question Header */}
                    <div className="flex items-start justify-between gap-2 border-b border-slate-800/80 pb-2">
                      <div className="min-w-0">
                        <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                          {ex.askedBy ? `Asked by ${ex.askedBy}` : 'Question'}
                        </span>
                        <p className="text-xs font-medium text-slate-200 break-words">
                          {ex.question}
                        </p>
                      </div>
                      <span className="text-[10px] font-mono text-slate-500 shrink-0">
                        {Math.round(res.latencyMs)} ms
                      </span>
                    </div>

                    {/* Transparent Synthesis / Fallback Badge */}
                    <div
                      data-testid="concierge-mode-badge"
                      className={`flex items-start gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] ${
                        synthMode.mode === 'live_llm'
                          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                          : synthMode.mode === 'deterministic_fallback'
                          ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
                          : synthMode.mode === 'clarification_required'
                          ? 'border-sky-500/30 bg-sky-500/10 text-sky-200'
                          : 'border-slate-700 bg-slate-900 text-slate-300'
                      }`}
                    >
                      {synthMode.isFallback ? (
                        <Info className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      ) : (
                        <ShieldCheck className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      )}
                      <div className="min-w-0">
                        <span className="font-semibold">{synthMode.label}</span>
                        <span className="block text-[10px] opacity-85 break-words">
                          {synthMode.description}
                        </span>
                      </div>
                    </div>

                    {/* Verbatim Backend Answer */}
                    <p
                      data-testid="concierge-answer-text"
                      className="text-xs text-slate-100 leading-relaxed whitespace-pre-line break-words"
                    >
                      {res.answer}
                    </p>

                    {/* Explicit Grounded Citations (sourceEvents + source cards) */}
                    {hasSources && (
                      <div
                        data-testid="concierge-citations"
                        className="space-y-2 rounded-lg border border-sky-500/20 bg-sky-950/20 p-2.5"
                      >
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="text-[10px] font-semibold uppercase tracking-wider text-sky-300">
                            Grounded Sources:
                          </span>
                          {res.sourceEvents.map((srcId) => (
                            <span
                              key={srcId}
                              data-testid={`citation-badge-${srcId}`}
                              className="rounded-md border border-sky-500/30 bg-sky-500/15 px-1.5 py-0.5 text-[10px] font-mono text-sky-200"
                            >
                              {srcId}
                            </span>
                          ))}
                        </div>

                        {res.sources && res.sources.length > 0 && (
                          <div className="space-y-1.5">
                            {res.sources.slice(0, 3).map((src) => {
                              const recMatch = res.recommendations?.find(
                                (r) => r.venueId === src.venueId
                              );
                              return (
                                <div
                                  key={src.sourceId}
                                  className="rounded-lg border border-slate-800/90 bg-slate-900/80 p-2 text-[11px] space-y-1"
                                >
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-semibold text-white truncate">
                                      {src.venueName}
                                    </span>
                                    <span className="font-mono text-emerald-300 shrink-0">
                                      {Number(src.pricePerPerson).toFixed(2)} {src.currency}
                                    </span>
                                  </div>
                                  <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[10px] text-slate-400">
                                    <span className="capitalize">{src.category}</span>
                                    <span className="inline-flex items-center gap-0.5 text-amber-300">
                                      <Star className="h-2.5 w-2.5 fill-amber-300" />
                                      {src.rating.toFixed(1)}
                                    </span>
                                    {src.openTime && src.closeTime && (
                                      <span className="inline-flex items-center gap-0.5 font-mono">
                                        <Clock className="h-2.5 w-2.5" />
                                        {src.openTime}–{src.closeTime}
                                      </span>
                                    )}
                                    {recMatch?.distanceKm !== null &&
                                      recMatch?.distanceKm !== undefined && (
                                        <span className="inline-flex items-center gap-0.5">
                                          <MapPin className="h-2.5 w-2.5 text-sky-400" />
                                          {recMatch.distanceKm.toFixed(2)} km
                                        </span>
                                      )}
                                  </div>
                                  {src.dietaryTags.length > 0 && (
                                    <div className="flex flex-wrap gap-1 pt-0.5">
                                      {src.dietaryTags.map((tag) => (
                                        <span
                                          key={tag}
                                          className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] text-slate-300"
                                        >
                                          {tag}
                                        </span>
                                      ))}
                                    </div>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        )}
                      </div>
                    )}

                    {/* Applied Constraints & Optional Rejection Highlights */}
                    <div className="flex flex-wrap items-center justify-between gap-1.5 text-[10px] text-slate-400 pt-1 border-t border-slate-800/70">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {res.constraintsApplied.effectiveBudgetCeiling != null && (
                          <span className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5">
                            Budget ≤ {Number(res.constraintsApplied.effectiveBudgetCeiling).toFixed(2)}{' '}
                            {res.constraintsApplied.currency}
                          </span>
                        )}
                        {res.constraintsApplied.requiredDietaryTags.map((tag) => (
                          <span
                            key={tag}
                            className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5"
                          >
                            Diet: {tag}
                          </span>
                        ))}
                        {res.constraintsApplied.proximityApplied &&
                          res.constraintsApplied.radiusKm != null && (
                            <span className="rounded bg-slate-900 border border-slate-800 px-1.5 py-0.5">
                              Radius ≤ {res.constraintsApplied.radiusKm} km
                            </span>
                          )}
                      </div>

                      {res.rejectedCount > 0 && res.rejectionHighlights.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedRejectionsId(isRejectionsOpen ? null : ex.id)
                          }
                          className="text-sky-400 hover:text-sky-300 underline shrink-0"
                        >
                          {res.rejectedCount} filtered out
                        </button>
                      )}
                    </div>

                    {isRejectionsOpen && res.rejectionHighlights.length > 0 && (
                      <div className="rounded-lg border border-slate-800 bg-slate-900/70 p-2 space-y-1 text-[10px] text-slate-400">
                        {res.rejectionHighlights.map((rej) => (
                          <div key={rej.venueId} className="break-words">
                            <span className="font-semibold text-slate-300">{rej.venueName}:</span>{' '}
                            {rej.reasonCodes.join(', ')}
                          </div>
                        ))}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* ==================================================================== */}
      {/* TAB 2: REAL-TIME GROUP CHAT PANEL                                    */}
      {/* ==================================================================== */}
      {activeTab === 'chat' && (
        <div
          id="panel-group-chat"
          role="tabpanel"
          aria-labelledby="tab-group-chat"
          data-testid="chat-panel-body"
          className="p-3.5 sm:p-4 space-y-3 min-w-0 max-w-full flex flex-col"
        >
          {/* Reconnect / Socket Error Notice */}
          {!isConnected && connectionError && (
            <div
              data-testid="chat-reconnect-banner"
              className="flex items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-2.5 py-1.5 text-[11px] text-amber-200"
            >
              <span className="truncate">{connectionError}</span>
              <button
                type="button"
                onClick={loadChatHistory}
                className="inline-flex items-center gap-1 text-[10px] font-semibold text-amber-300 hover:text-white shrink-0"
              >
                <RefreshCw className="h-3 w-3" />
                <span>Sync</span>
              </button>
            </div>
          )}

          {/* Chat History Toolbar */}
          <div className="flex items-center justify-between text-[11px] text-slate-400">
            <span>
              {messages.length} {messages.length === 1 ? 'message' : 'messages'}
            </span>
            <button
              type="button"
              data-testid="chat-refresh-btn"
              onClick={loadChatHistory}
              disabled={isLoadingChat}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-950/70 px-2 py-1 text-[10px] font-medium text-slate-300 hover:text-white transition disabled:opacity-50"
            >
              <RefreshCw className={`h-3 w-3 ${isLoadingChat ? 'animate-spin' : ''}`} />
              <span>Refresh</span>
            </button>
          </div>

          {/* History Fetch Error */}
          {chatError && (
            <div
              role="alert"
              data-testid="chat-history-error"
              className="flex items-center justify-between gap-2 rounded-xl border border-rose-500/40 bg-rose-500/10 p-2.5 text-xs text-rose-200"
            >
              <div className="flex items-center gap-2 min-w-0">
                <AlertCircle className="h-4 w-4 text-rose-400 shrink-0" />
                <span className="break-words">{chatError}</span>
              </div>
              <button
                type="button"
                onClick={loadChatHistory}
                className="rounded-lg bg-rose-500/20 px-2 py-1 text-[10px] font-semibold text-rose-100 hover:bg-rose-500/30 shrink-0"
              >
                Retry
              </button>
            </div>
          )}

          {/* Scrollable Message Timeline */}
          <div
            data-testid="chat-messages-list"
            className="space-y-2.5 max-h-[360px] min-h-[180px] overflow-y-auto rounded-xl border border-slate-800/80 bg-slate-950/50 p-3"
          >
            {isLoadingChat && messages.length === 0 ? (
              <div
                data-testid="chat-loading-state"
                className="flex flex-col items-center justify-center py-10 text-xs text-slate-400 gap-2"
              >
                <Loader2 className="h-5 w-5 animate-spin text-brand-400" />
                <span>Loading conversation history...</span>
              </div>
            ) : messages.length === 0 ? (
              <div
                data-testid="chat-empty-state"
                className="flex flex-col items-center justify-center py-10 text-center space-y-1.5"
              >
                <MessageSquare className="h-6 w-6 text-slate-600" />
                <p className="text-xs font-semibold text-slate-300">No messages yet</p>
                <p className="text-[11px] text-slate-500 max-w-xs">
                  Start coordinating with your co-travelers. All room members receive updates in
                  real time.
                </p>
              </div>
            ) : (
              messages.map((msg) => {
                const isOwn = Boolean(user?.id && msg.userId && msg.userId === user.id && msg.msgType === 'chat');
                const isAi = msg.msgType === 'ai_answer';
                const isConflict = msg.msgType === 'conflict';
                const isSystem = msg.msgType === 'system';
                const citations = isAi ? extractCitationsFromChatMessage(msg) : null;

                if (isSystem || isConflict) {
                  return (
                    <div
                      key={msg.id || msg.messageId}
                      data-testid={`chat-msg-${msg.id || msg.messageId}`}
                      className={`rounded-lg border px-2.5 py-1.5 text-[11px] flex items-start gap-1.5 ${
                        isConflict
                          ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
                          : 'border-slate-800 bg-slate-900/70 text-slate-400'
                      }`}
                    >
                      {isConflict && <AlertTriangle className="h-3.5 w-3.5 text-amber-400 shrink-0 mt-0.5" />}
                      <div className="min-w-0 flex-1">
                        <span className="break-words">{msg.body}</span>
                        <span className="ml-2 text-[9px] opacity-70">
                          {formatMessageTime(msg.createdAt || msg.timestamp)}
                        </span>
                      </div>
                    </div>
                  );
                }

                if (isAi) {
                  return (
                    <div
                      key={msg.id || msg.messageId}
                      data-testid={`chat-msg-${msg.id || msg.messageId}`}
                      className="rounded-xl border border-sky-500/30 bg-sky-950/30 p-2.5 space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px]">
                        <span className="inline-flex items-center gap-1 font-semibold text-sky-300">
                          <Bot className="h-3 w-3" />
                          <span>AI Concierge</span>
                          {citations?.fallbackUsed && (
                            <span className="rounded bg-amber-500/20 px-1 py-0.2 text-[9px] text-amber-200">
                              Fallback
                            </span>
                          )}
                        </span>
                        <span className="text-slate-500">
                          {formatMessageTime(msg.createdAt || msg.timestamp)}
                        </span>
                      </div>
                      {citations?.question && (
                        <p className="text-[10px] italic text-slate-400 break-words">
                          Re: &ldquo;{citations.question}&rdquo;
                        </p>
                      )}
                      <p className="text-xs text-slate-100 leading-relaxed whitespace-pre-line break-words">
                        {msg.body}
                      </p>
                      {citations && citations.sourceEvents.length > 0 && (
                        <div className="flex flex-wrap items-center gap-1 pt-1">
                          <span className="text-[9px] uppercase tracking-wider text-sky-400">
                            Sources:
                          </span>
                          {citations.sourceEvents.map((src) => (
                            <span
                              key={src}
                              className="rounded border border-sky-500/30 bg-sky-500/15 px-1.5 py-0.2 text-[9px] font-mono text-sky-200"
                            >
                              {src}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  );
                }

                return (
                  <div
                    key={msg.id || msg.messageId}
                    data-testid={`chat-msg-${msg.id || msg.messageId}`}
                    className={`flex flex-col ${isOwn ? 'items-end' : 'items-start'}`}
                  >
                    <div
                      className={`max-w-[88%] rounded-xl px-3 py-2 text-xs space-y-1 ${
                        isOwn
                          ? 'bg-brand-600/25 border border-brand-500/40 text-white'
                          : 'bg-slate-900 border border-slate-800 text-slate-100'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-3 text-[10px]">
                        <span className={`font-semibold ${isOwn ? 'text-brand-300' : 'text-slate-300'}`}>
                          {isOwn ? 'You' : msg.senderName}
                        </span>
                        <span className="text-slate-500">
                          {formatMessageTime(msg.createdAt || msg.timestamp)}
                        </span>
                      </div>
                      <p className="leading-relaxed whitespace-pre-wrap break-words">{msg.body}</p>
                    </div>
                  </div>
                );
              })
            )}
            <div ref={chatEndRef} />
          </div>

          {/* Send Error Banner */}
          {sendError && (
            <div
              role="alert"
              data-testid="chat-send-error"
              className="flex items-center justify-between gap-2 rounded-lg border border-rose-500/40 bg-rose-500/10 px-2.5 py-1.5 text-[11px] text-rose-200"
            >
              <span className="break-words">{sendError}</span>
              <button
                type="button"
                onClick={() => setSendError(null)}
                aria-label="Dismiss send error"
                className="text-rose-300 hover:text-white shrink-0 px-1"
              >
                ×
              </button>
            </div>
          )}

          {/* Chat Composer Form */}
          <form onSubmit={handleSendChat} className="space-y-1.5">
            <div className="flex items-center gap-2">
              <label htmlFor="chat-message-input" className="sr-only">
                Send a message to the Trip Room
              </label>
              <input
                id="chat-message-input"
                data-testid="chat-message-input"
                type="text"
                maxLength={MAX_MESSAGE_LENGTH}
                value={draftMessage}
                onChange={(e) => {
                  setDraftMessage(e.target.value);
                  if (sendError) setSendError(null);
                }}
                placeholder="Message your trip group..."
                disabled={isSendingChat}
                className="flex-1 min-w-0 rounded-xl border border-slate-800 bg-slate-950/90 px-3 py-2 text-xs text-white placeholder-slate-500 focus:border-brand-500 focus:outline-none focus:ring-1 focus:ring-brand-500 disabled:opacity-50"
              />
              <button
                type="submit"
                data-testid="chat-send-btn"
                disabled={isSendingChat || !draftMessage.trim()}
                className="inline-flex items-center gap-1 rounded-xl bg-brand-600 px-3 py-2 text-xs font-semibold text-white hover:bg-brand-500 disabled:opacity-50 transition shrink-0"
                aria-label="Send chat message"
              >
                {isSendingChat ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                ) : (
                  <Send className="h-3.5 w-3.5" />
                )}
                <span className="hidden sm:inline">Send</span>
              </button>
            </div>
            {draftMessage.length > 1600 && (
              <p className="text-right text-[10px] text-slate-500">
                {draftMessage.length} / {MAX_MESSAGE_LENGTH}
              </p>
            )}
          </form>
        </div>
      )}
    </section>
  );
};
