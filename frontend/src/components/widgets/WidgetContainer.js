import React from "react";
import { getWidget } from "./WidgetRegistry";

/**
 * Widget Container Component
 *
 * Serves as a wrapper for all widget types with:
 * - Error boundary to catch widget rendering errors
 * - Standardized props interface
 * - Consistent styling wrapper
 * - Support for agent namespacing (multi-agent compatibility)
 */
class WidgetContainer extends React.Component {
  constructor(props) {
    super(props);
    this.state = {
      hasError: false,
      error: null,
      processedData: null,
    };
  }

  /**
   * Process widget data in a standardized way for all widget types.
   * Ensures consistent handling of different data formats and structures.
   *
   * @param {Object} widgetData - The raw widget data
   * @param {string} widgetType - The type of widget
   * @returns {Object} - Processed data ready for rendering
   */
  processWidgetData(widgetData, widgetType) {
    if (!widgetData) {
      console.warn("WidgetContainer: no widget data provided");
      return null;
    }

    // Extract metadata for enhanced processing
    const metadata = widgetData.metadata || {};

    // Use API-determined widget type if available, fallback to passed type
    const effectiveWidgetType = metadata.widgetType || widgetType;

    // Extract the data property, or use the whole object if no data property
    let processedData = widgetData.data || widgetData;

    // Handle stringified JSON data
    if (
      typeof processedData === "string" &&
      (processedData.startsWith("[") || processedData.startsWith("{"))
    ) {
      try {
        processedData = JSON.parse(processedData);
      } catch (error) {
        console.error(
          "WidgetContainer: failed to parse widget data:",
          error.message,
        );

        // Add error information to the processed data
        if (typeof processedData === "object") {
          processedData.parseError = true;
          processedData.errorMessage = error.message;
        }
      }
    }

    // Ensure processedData is an object we can add properties to
    if (typeof processedData !== "object" || processedData === null) {
      processedData = { value: processedData };
    }

    // Add refresh metadata to the processed data for widget rendering
    if (metadata.freshData) {
      processedData.refreshTimestamp = metadata.refreshTimestamp;
      processedData.freshData = true;
    }

    // Type-specific processing using the effective widget type
    switch (effectiveWidgetType) {
      case "aggregation":
        // If data is an array with a single item, extract that item
        if (Array.isArray(processedData) && processedData.length === 1) {
          processedData = processedData[0];
        }
        break;

      case "table":
        // Ensure table data is in the correct format
        if (
          Array.isArray(processedData) &&
          !processedData.headers &&
          !processedData.columns
        ) {
          // Convert array data to table format
          const headers =
            processedData.length > 0 ? Object.keys(processedData[0]) : [];

          const rows = processedData.map((item) =>
            headers.map((header) => item[header] ?? ""),
          );

          processedData = { headers, rows, columns: headers };
        }
        // Handle case where we have rows but need to ensure headers/columns are aligned
        else if (processedData.rows && Array.isArray(processedData.rows)) {
          if (!processedData.headers && processedData.columns) {
            processedData.headers = processedData.columns;
          } else if (!processedData.columns && processedData.headers) {
            processedData.columns = processedData.headers;
          }

          // If neither exists but we have rows with data, try to generate headers
          if (
            !processedData.headers &&
            !processedData.columns &&
            processedData.rows.length > 0 &&
            Array.isArray(processedData.rows[0])
          ) {
            const columnCount = processedData.rows[0].length;
            const generatedHeaders = Array.from(
              { length: columnCount },
              (_, i) => `Column ${i + 1}`,
            );
            processedData.headers = generatedHeaders;
            processedData.columns = generatedHeaders;
          }
        }
        break;

      case "comparison":
        // Ensure comparison data is in the correct format
        if (Array.isArray(processedData) && !processedData.items) {
          processedData = { items: processedData };
        }
        break;

      case "chart":
        // ChartWidget needs title and fallback_table from widgetData (not widgetData.data)
        processedData = {
          ...processedData,
          title:
            widgetData.title ||
            (processedData.layout && processedData.layout.title) ||
            "",
          fallback_table: widgetData.fallback_table || [],
        };
        break;
    }

    // Add metadata to processed data for component access
    if (metadata && Object.keys(metadata).length > 0) {
      processedData = { ...processedData, metadata };
    }

    return processedData;
  }

  // Error boundary to catch widget rendering errors
  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidMount() {
    const { widgetType, widgetData } = this.props;
    const processedData = this.processWidgetData(widgetData, widgetType);
    this.setState({ processedData });
  }

  componentDidUpdate(prevProps) {
    const { widgetType, widgetData, widgetTransition } = this.props;

    // Check if we need to reprocess the data
    if (
      prevProps.widgetType !== widgetType ||
      prevProps.widgetData !== widgetData ||
      prevProps.widgetTransition !== widgetTransition ||
      (widgetData?.metadata?.refreshTimestamp &&
        widgetData?.metadata?.refreshTimestamp !==
          prevProps.widgetData?.metadata?.refreshTimestamp)
    ) {
      const processedData = this.processWidgetData(widgetData, widgetType);
      this.setState({ processedData });
    }
  }

  componentDidCatch(error, errorInfo) {
    // VULN-010: Log only message, not stack/componentStack/widget data
    console.error("WidgetContainer: widget rendering failed:", error.message);

    if (this.props.onError) {
      this.props.onError(error);
    }
  }

  render() {
    const {
      widgetType,
      widgetData,
      onAction,
      agentNamespace = null,
      className = "",
      showFallback = false,
      messageId = null,
      widgetTransition = null,
    } = this.props;

    // Handle error state - show fallback content
    if (this.state.hasError) {
      return (
        <div className="widget-error">
          <div className="widget-error-message">Widget failed to render</div>
          <div className="widget-error-fallback">
            {widgetData?.fallback || "No fallback content available"}
          </div>
          {process.env.NODE_ENV !== "production" && (
            <details className="widget-error-details">
              <summary>Error details</summary>
              <pre>{this.state.error && this.state.error.toString()}</pre>
            </details>
          )}
        </div>
      );
    }

    // Use API-defined widget type if available
    const effectiveWidgetType = widgetData?.metadata?.widgetType || widgetType;

    // Get the appropriate widget component
    const WidgetComponent = getWidget(effectiveWidgetType, agentNamespace);

    // Merge all available metadata
    const combinedMetadata = {
      ...(widgetData?.metadata || {}),
      messageId,
      widgetTransition,
    };

    // Wrap action handler to add widget context
    const handleAction = (actionType, actionData) => {
      if (onAction) {
        onAction(actionType, {
          ...actionData,
          _widgetContext: {
            widgetType: effectiveWidgetType,
            agentNamespace,
            metadata: combinedMetadata,
            transitionInfo: widgetTransition,
          },
        });
      }
    };

    // Build CSS class names
    const containerClassName =
      `widget-container widget-type-${effectiveWidgetType} ${className}`.trim();

    const transitionClass = widgetTransition
      ? `widget-transitioning widget-from-${widgetTransition.from} widget-to-${widgetTransition.to}`
      : "";

    const finalClassName = `${containerClassName} ${transitionClass}`.trim();

    return (
      <div className={finalClassName} data-message-id={messageId}>
        {/* Render widget component with properly processed data */}
        <WidgetComponent
          data={this.state.processedData}
          onAction={handleAction}
          metadata={combinedMetadata}
          widgetTransition={widgetTransition}
        />

        {/* Optional fallback toggle and display */}
        {showFallback && widgetData?.fallback && (
          <div className="widget-fallback">
            <details>
              <summary>Show as text</summary>
              <div className="fallback-content">{widgetData?.fallback}</div>
            </details>
          </div>
        )}
      </div>
    );
  }
}

export default WidgetContainer;
