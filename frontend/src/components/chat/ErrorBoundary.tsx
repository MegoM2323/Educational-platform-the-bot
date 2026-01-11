import { ReactNode, Component, ReactElement, ErrorInfo } from "react";
import { logger } from "@/utils/logger";
import { AlertCircle, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  hasError: boolean;
  error: Error | null;
  errorInfo: ErrorInfo | null;
  errorCount: number;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  constructor(props: ErrorBoundaryProps) {
    super(props);
    this.state = {
      hasError: false,
      error: null,
      errorInfo: null,
      errorCount: 0,
    };
  }

  static getDerivedStateFromError(error: Error): Partial<ErrorBoundaryState> {
    return {
      hasError: true,
      error,
    };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    logger.error("[ErrorBoundary] Chat component error caught:", {
      error: error.message,
      stack: error.stack,
      componentStack: errorInfo.componentStack,
    });

    this.setState((prev) => ({
      errorInfo,
      errorCount: prev.errorCount + 1,
    }));

    if (this.state.errorCount >= 3) {
      logger.error("[ErrorBoundary] Too many errors, suggesting page reload");
    }
  }

  handleReset = () => {
    this.setState({
      hasError: false,
      error: null,
      errorInfo: null,
    });
  };

  handleReload = () => {
    window.location.reload();
  };

  render(): ReactElement {
    if (this.state.hasError) {
      return (
        <div className="flex items-center justify-center h-screen w-full bg-background">
          <div className="max-w-md w-full space-y-6 p-8 border rounded-lg bg-card">
            <div className="flex justify-center">
              <div className="rounded-full bg-destructive/10 p-3">
                <AlertCircle className="w-6 h-6 text-destructive" />
              </div>
            </div>

            <div className="space-y-2 text-center">
              <h2 className="text-lg font-semibold">Ошибка в чате</h2>
              <p className="text-sm text-muted-foreground">
                Произошла неожиданная ошибка. Пожалуйста, попробуйте еще раз.
              </p>
            </div>

            {this.state.error && (
              <details className="text-xs text-muted-foreground bg-muted/50 p-3 rounded border border-muted">
                <summary className="cursor-pointer font-medium">
                  Детали ошибки
                </summary>
                <pre className="mt-2 whitespace-pre-wrap break-words overflow-auto max-h-40">
                  {this.state.error.message}
                  {this.state.errorInfo?.componentStack && (
                    <>
                      {"\n\n"}
                      {this.state.errorInfo.componentStack}
                    </>
                  )}
                </pre>
              </details>
            )}

            <div className="space-y-3">
              <Button
                onClick={this.handleReset}
                variant="default"
                className="w-full"
              >
                <RotateCcw className="w-4 h-4 mr-2" />
                Попробовать снова
              </Button>

              <Button
                onClick={this.handleReload}
                variant="outline"
                className="w-full"
              >
                Перезагрузить страницу
              </Button>
            </div>

            {this.state.errorCount >= 3 && (
              <p className="text-xs text-destructive/75 text-center">
                Несколько ошибок подряд. Рекомендуем перезагрузить страницу.
              </p>
            )}
          </div>
        </div>
      );
    }

    return this.props.children as ReactElement;
  }
}
