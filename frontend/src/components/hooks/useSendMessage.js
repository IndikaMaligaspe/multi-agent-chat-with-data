import { useCallback, useState } from "react";
import { sendQuery, analyzeQuery } from "../../services/api";

/**
 * Custom hook for sending messages to the API
 *
 * @param {Object} options - Configuration options
 * @param {Function} options.onMessageSent - Callback when message is sent
 * @param {Function} options.onResponseReceived - Callback when response is received
 * @param {Function} options.onError - Callback when an error occurs
 * @param {Function} options.getCurrentWidgetType - Optional function to get current widget type
 * @returns {Object} Send message functionality and state
 */
const useSendMessage = ({
  onMessageSent = null,
  onResponseReceived = null,
  onError = null,
  getCurrentWidgetType = null,
} = {}) => {
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState(null);
  const [lastQuery, setLastQuery] = useState("");
  const [lastResponse, setLastResponse] = useState(null);
  const [lastWidgetType, setLastWidgetType] = useState(null);

  /**
   * Send a query to the backend API
   *
   * @param {string} query - User query to send
   * @param {Object} options - Additional options
   * @returns {Promise<Object>} Response data
   */
  const sendMessage = useCallback(
    async (query, options = {}) => {
      if (!query || query.trim() === "") {
        const emptyQueryError = new Error("Please enter a query");
        setError(emptyQueryError);
        if (onError) onError(emptyQueryError);
        return null;
      }

      setIsLoading(true);
      setError(null);
      setLastQuery(query);

      try {
        // Determine current widget type for transition tracking
        let previousWidgetType = null;
        if (getCurrentWidgetType) {
          previousWidgetType = getCurrentWidgetType();
        } else if (lastWidgetType) {
          previousWidgetType = lastWidgetType;
        } else if (lastResponse?.answer?.metadata?.widgetType) {
          previousWidgetType = lastResponse.answer.metadata.widgetType;
        }

        // Call onMessageSent callback if provided
        if (onMessageSent) {
          onMessageSent(query, options);
        }

        // Add a timestamp to force new requests for similar queries
        const timestamp = new Date().getTime();

        // Determine if this is an analytics query that should use the analyze endpoint
        const isAnalyticsQuery =
          options.isAnalyticsQuery ||
          /\b(chart|trend|correlation|statistics|forecast|outlier|analyze)\b/i.test(
            query,
          );

        // Common request options
        const requestOptions = {
          additionalData: {
            ...(options.additionalData || {}),
            _timestamp: timestamp,
          },
          headers: {
            ...(options.headers || {}),
            "Cache-Control": "no-cache, no-store",
          },
          previousWidgetType: previousWidgetType,
          forceRefresh: true,
        };

        // Send the query to the appropriate API endpoint
        const response = isAnalyticsQuery
          ? await analyzeQuery(query, options.context || {}, requestOptions)
          : await sendQuery(query, requestOptions);

        // Extract and store the new widget type for future transitions
        if (response?.answer?.metadata?.widgetType) {
          setLastWidgetType(response.answer.metadata.widgetType);

          // Force explicitly set the type field if it's missing
          if (response.answer.metadata?.widgetType && !response.answer.type) {
            response.answer.type = response.answer.metadata.widgetType;
          }

          // Additional fix for table widget data structure
          if (
            response.answer.metadata?.widgetType === "table" &&
            response.answer.data
          ) {
            // Ensure both columns and headers properties exist
            if (response.answer.data.columns && !response.answer.data.headers) {
              response.answer.data.headers = response.answer.data.columns;
            } else if (
              !response.answer.data.columns &&
              response.answer.data.headers
            ) {
              response.answer.data.columns = response.answer.data.headers;
            }

            // If we have rows but missing headers/columns, generate them based on first row length
            if (
              response.answer.data.rows?.length > 0 &&
              (!response.answer.data.columns || !response.answer.data.headers)
            ) {
              const firstRowLength = Array.isArray(response.answer.data.rows[0])
                ? response.answer.data.rows[0].length
                : Object.keys(response.answer.data.rows[0]).length;

              const generatedHeaders = Array.from(
                { length: firstRowLength },
                (_, i) => `Column ${i + 1}`,
              );

              response.answer.data.columns = generatedHeaders;
              response.answer.data.headers = generatedHeaders;
            }
          }
        }

        // Update state with response
        setLastResponse(response);
        setIsLoading(false);

        // Call onResponseReceived callback if provided
        if (onResponseReceived) {
          onResponseReceived(response, query, options);
        }

        return response;
      } catch (err) {
        // VULN-010: Only log the error message, not query/options/stack
        console.error("Error sending message:", err.message);

        setError(err);
        setIsLoading(false);

        if (onError) {
          onError(err, query, options);
        }

        return null;
      }
    },
    [
      onMessageSent,
      onResponseReceived,
      onError,
      getCurrentWidgetType,
      lastWidgetType,
      lastResponse,
    ],
  );

  /**
   * Reset the error state
   */
  const clearError = useCallback(() => {
    setError(null);
  }, []);

  /**
   * Reset all state
   */
  const reset = useCallback(() => {
    setIsLoading(false);
    setError(null);
    setLastQuery("");
    setLastResponse(null);
    setLastWidgetType(null);
  }, []);

  /**
   * Send an analytics query to the backend
   *
   * @param {string} query - User query to send
   * @param {Object} context - Optional context data
   * @param {Object} options - Additional options
   * @returns {Promise<Object>} Response data
   */
  const sendAnalyticsQuery = useCallback(
    async (query, context = {}, options = {}) => {
      return sendMessage(query, {
        ...options,
        isAnalyticsQuery: true,
        context,
      });
    },
    [sendMessage],
  );

  return {
    sendMessage,
    sendAnalyticsQuery,
    isLoading,
    error,
    clearError,
    reset,
    lastQuery,
    lastResponse,
    lastWidgetType,
  };
};

export default useSendMessage;
