"""Pure QSS construction for the main window. No widget mutation here.

The QSS is byte-for-byte the same f-string as in the pre-extraction MainWindow.
"""

def build_main_stylesheet(*, dark, bg, surface, foreground, muted, accent, border, sidebar, hover, button_hover, button_press, check_icon, combo_arrow):
    return f'''
            QMainWindow, QWidget {{ background: {bg}; color: {foreground}; font-family: "Segoe UI"; font-size: 13px; }}
            QFrame#sidebar, QFrame#workSurface, QFrame#primaryNavigation {{ background: {surface}; border: 1px solid {border}; border-radius: 13px; }}
            QPushButton#primaryNavigationButton {{ text-align: left; padding: 8px 10px; border: 1px solid transparent; border-radius: 7px; background: transparent; color: {foreground}; }}
            QFrame#sidebarUpdateFrame {{ background: {sidebar}; border: 1px solid {border}; border-radius: 11px; }}
            QLabel#sidebarBrandIcon {{ background: transparent; border: none; }}
            QLabel#sidebarBrandName {{ background: transparent; color: {foreground}; font-size: 12px; font-weight: 700; }}
            QLabel#sidebarVersionLabel {{ background: transparent; color: {muted}; font-size: 10px; font-weight: 500; }}
            QLabel#sidebarUpdateStatus {{ background: transparent; border: none;
                color: {muted}; font-size: 11px; padding: 0; margin: 0; }}
            QLabel#sidebarUpdateStatus[updateAvailable="true"] {{ color: {'#F4BD4A' if dark else '#98610B'}; font-weight: 650; }}
            QPushButton#sidebarUpdateAction {{ background: {surface}; color: {foreground};
                border: 1px solid {border}; border-radius: 8px; padding: 0 8px;
                font-size: 11px; font-weight: 650; text-align: center; }}
            QPushButton#sidebarUpdateAction:hover:enabled {{ background: {hover}; border-color: {accent}; }}
            QPushButton#sidebarUpdateAction:disabled {{ color: {muted}; }}
            QPushButton#sidebarUpdateButton {{ background: transparent; color: {muted}; border: 1px solid {border}; border-radius: 15px; font-size: 17px; font-weight: 700; padding: 0; }}
            /* Keep the small status check centered: do not paint a large hover strip. */
            QPushButton#sidebarUpdateButton:hover:enabled {{ background: {hover}; border-color: {accent}; }}
            QPushButton#sidebarUpdateButton:pressed:enabled {{ background: {button_press}; }}
            QPushButton#sidebarUpdateButton[updateState="current"] {{ color: {'#22c55e' if dark else '#15803d'}; }}
            QPushButton#sidebarUpdateButton[updateState="available"] {{ color: {accent}; }}
            QPushButton#compactNavigationButton {{ padding: 7px 13px; font-weight: 600; }}
            QMenu#systemStatusMenu {{
                background-color: {surface};
                color: {foreground};
                border: 1px solid {border};
                border-radius: 12px;
                padding: 6px;
            }}
            QMenu#systemStatusMenu::item {{
                padding: 8px 14px;
                border-radius: 8px;
                font-size: 13px;
                font-weight: 500;
            }}
            QMenu#systemStatusMenu::item:selected {{
                background-color: {hover};
                color: {foreground};
            }}
            QMenu#systemStatusMenu::item:disabled {{
                color: {muted};
                font-size: 12px;
                font-weight: 600;
                padding: 6px 14px;
                background-color: transparent;
            }}
            QMenu#systemStatusMenu::separator {{
                height: 1px;
                background: {border};
                margin: 5px 8px;
            }}
            QPushButton#primaryNavigationButton:hover {{ background: {hover}; }}
            QPushButton#primaryNavigationButton:checked {{ background: {accent}; color: white; border-color: {accent}; font-weight: 700; }}
            /* Table palettes must be explicit: native Windows light alternate
               rows otherwise turn nearly white against a dark interface. */
            QTableWidget#operationQueueTable, QTableWidget#operationHistoryTable {{
                background-color: {bg}; alternate-background-color: {surface};
                color: {foreground}; gridline-color: {border};
                border: 1px solid {border}; border-radius: 8px;
                selection-background-color: {accent}; selection-color: white;
                outline: none;
            }}
            QTableWidget#operationQueueTable::item, QTableWidget#operationHistoryTable::item {{
                padding: 4px 7px; border: none; color: {foreground};
            }}
            QTableWidget#operationQueueTable::item:selected, QTableWidget#operationHistoryTable::item:selected {{
                background: {accent}; color: white;
            }}
            QTableWidget#operationQueueTable QHeaderView::section,
            QTableWidget#operationHistoryTable QHeaderView::section {{
                background: {sidebar}; color: {foreground};
                border: none; border-bottom: 1px solid {border};
                padding: 8px 7px; font-weight: 700;
            }}
            QLabel#queueGroupHeading {{ color: {muted}; font-size: 11px; font-weight: 700;
                padding: 4px 0 0 0; background: transparent; }}
            QLabel#settingsFooterNote {{ color: {muted}; font-size: 12px; }}
            QPushButton#settingsSaveButton {{ background: {accent}; color: white;
                border-color: {accent}; font-weight: 700; }}
            QPushButton#settingsSaveButton:hover:enabled {{ background: {button_hover};
                color: {foreground}; }}
            QFrame#sectionNavigation {{ background: transparent; border: none; }}
            QScrollArea#sectionTabsScroll {{ background: transparent; border: none; }}
            QScrollArea#sectionTabsScroll > QWidget > QWidget {{ background: transparent; }}
            QPushButton#sectionTabButton {{ background: {sidebar}; color: {muted}; border: 1px solid {border};
                border-radius: 7px; padding: 6px 12px; font-size: 12px; }}
            QPushButton#sectionTabButton:hover {{ background: {hover}; color: {foreground}; }}
            QPushButton#sectionTabButton:checked {{ background: {accent}; color: white;
                border-color: {accent}; font-weight: 600; }}
            QScrollArea#nestedNavigation {{ background: transparent; border: none; }}
            QPushButton#nestedNavigationButton {{ text-align: left; padding: 5px 8px; background: transparent;
                border: 1px solid transparent; border-radius: 6px; color: {muted}; font-size: 12px; }}
            QPushButton#nestedNavigationButton:hover {{ background: {hover}; color: {foreground}; }}
            QPushButton#nestedNavigationButton[activeNested="true"] {{ background: {accent}; color: white;
                border-color: {accent}; font-weight: 600; }}
            QFrame#sidebar {{ background: {sidebar}; }}
            QTabWidget::pane {{ border: none; background: {surface}; }}
            QTabBar::tab {{ background: {sidebar}; color: {foreground};
                border: 1px solid {border}; border-radius: 8px; padding: 8px 12px; margin: 2px 4px 6px 0; }}
            QTabBar::tab:hover {{ background: {hover}; }}
            QTabBar::tab:selected {{ background: {accent}; color: white; border-color: {accent}; font-weight: 700; }}
            QWidget#expertStageChooser, QWidget#expertChooserBody {{ background: transparent; }}
            QScrollArea#expertChooserScroll {{ background: transparent; border: none; }}
            QScrollArea#expertChooserScroll > QWidget {{ background: transparent; }}
            QLabel#releaseChooserHeading {{ background: transparent; color: {foreground};
                font-size: 17px; font-weight: 700; }}
            QLabel#releaseChooserSubtitle {{ background: transparent; color: {muted};
                font-size: 12px; }}
            QFrame#releaseTaskPanel {{ background: {surface}; border: 1px solid {border}; border-radius: 11px; }}
            QFrame#releaseSectionPanel {{ background: {surface}; border: 1px solid {border}; border-radius: 9px; }}
            QTableWidget#releaseVersionsTable {{ background: {bg}; alternate-background-color: {surface};
                color: {foreground}; gridline-color: {border}; border: 1px solid {border}; border-radius: 8px;
                selection-background-color: {accent}; selection-color: white; }}
            QTableWidget#releaseVersionsTable QHeaderView::section {{ background: {surface};
                color: {foreground}; padding: 7px 9px; border: 0; border-bottom: 1px solid {border}; }}
            QListWidget#registeredApplicationsList {{ background: {surface};
                color: {foreground}; border: 1px solid {border}; border-radius: 10px;
                padding: 4px; outline: none; }}
            QListWidget#registeredApplicationsList::item {{ background: transparent; border: none; margin: 0; padding: 0; }}
            QListWidget#registeredApplicationsList::item:hover {{ background: transparent; border: none; }}
            QListWidget#registeredApplicationsList::item:selected {{ background: transparent; border: none; outline: none; }}
            QWidget#registeredApplicationRow {{ background: transparent; border: none;
                border-bottom: 1px solid {border}; border-radius: 0; }}
            QWidget#registeredApplicationRow[alternate="true"] {{ background: transparent; border: none;
                border-bottom: 1px solid {border}; border-radius: 0; }}
            QWidget#registeredApplicationRow[selected="true"] {{ background: {hover};
                border: none; border-left: 2px solid {accent}; border-bottom: 1px solid {border};
                border-radius: 3px; }}
            QWidget#registeredApplicationRow QWidget#registeredApplicationNameCell {{ background: transparent; border: none; }}
            QWidget#registeredApplicationRow QLabel {{ background: transparent; border: none; }}
            QWidget#registeredApplicationsHeader {{ background: transparent; border: none; }}
            QLabel#registeredApplicationsColumnLabel {{ background: transparent;
                color: {muted}; font-size: 11px; font-weight: 700; }}
            QLabel#registeredApplicationGroupHeading {{ background: transparent; color: {muted}; font-size: 11px; font-weight: 700; }}
            QLabel#registeredApplicationName {{ background: transparent; color: {foreground}; font-weight: 600; font-size: 11px; }}
            QLabel#registeredApplicationMeta, QLabel#registeredApplicationKind,
            QLabel#registeredApplicationTechnology, QLabel#registeredApplicationVersion {{ background: transparent; color: {muted}; font-size: 11px; }}
            QWidget#registeredApplicationVersionCell {{ background: transparent; border: none; }}
            QWidget#registeredApplicationRow QLabel#registeredApplicationVersion[hasVersion="true"] {{
                background-color: {'rgba(42, 170, 111, 0.14)' if dark else 'rgba(16, 185, 129, 0.14)'};
                color: {'#a7f3d0' if dark else '#065f46'};
                border: 1px solid {'#3bb987' if dark else '#059669'}; border-radius: 11px;
                padding: 2px 9px; min-height: 20px;
                font-size: 11px; font-weight: 700;
            }}
            QFrame#registeredSelectedProjectPanel {{ background: {surface}; border: 1px solid {accent}; border-radius: 10px; }}
            QWidget#registeredSelectedProjectDetails, QWidget#registeredSelectedProjectActions {{ background: transparent; border: none; }}
            QFrame#registeredSelectedProjectSeparator {{ background: {border}; border: none; }}
            QLabel#registeredSourceRefreshStatus {{ color: {muted}; background: {surface};
                border: 1px solid {border}; border-radius: 6px; padding: 6px 10px;
                font-size: 11px; }}
            QLabel#registeredSelectedProjectIcon {{ background: transparent; border: none; padding: 0px; }}
            QWidget#registeredSelectedProjectFactRow, QLabel#registeredSelectedProjectFactIcon, QWidget#registeredActionCell, QWidget#registeredFilterCell {{ background: transparent; border: none; }}
            QPushButton#registeredClearSelectionButton {{ background: {surface}; color: {muted};
                border: 1px solid {border}; border-radius: 9px; padding: 0px;
                font-size: 20px; font-weight: 500; text-align: center; }}
            QPushButton#registeredClearSelectionButton:hover {{ background: {button_hover}; color: {foreground}; border-color: {accent}; }}
            QLabel#registeredSelectedProjectName {{ color: {foreground}; background: transparent;
                font-size: 14px; font-weight: 700; }}
            QLabel#registeredSelectedProjectMeta {{ color: {muted}; background: transparent; font-size: 11px; }}
            QLabel#registeredApplicationLastChecked {{ color: {muted}; background: transparent; font-size: 11px; }}
            /* Standalone registry actions must have their own rounded boundary.
               Adjacent controls are not a segmented-button group. */
            QPushButton#registeredProjectActionButton {{ margin: 0; background: {surface}; color: {foreground};
                border: 1px solid {border}; border-radius: 8px; padding: 4px 7px;
                font-size: 11px; font-weight: 600; text-align: center; }}
            QPushButton#registeredProjectActionButton:hover:enabled {{ background: {button_hover}; border-color: {accent}; }}
            QPushButton#registeredApplicationFilter {{ margin: 0; background: {surface}; color: {foreground};
                border: 1px solid {border}; border-radius: 7px; padding: 7px 12px; font-size: 12px; }}
            QPushButton#registeredApplicationFilter:checked {{ background: {accent}; color: white;
                border: 1px solid {accent}; font-weight: 700; }}
            QWidget#expertSourceFactPanel {{ background: transparent; border: none; }}
            QLabel#expertSourceFactValue {{ background: transparent; border: none;
                color: {muted}; font-size: 11px; font-weight: 400; padding: 0; }}
            QPushButton#releaseTaskCard {{ text-align: left; background: transparent; color: {foreground};
                border: none; border-radius: 6px; padding: 3px 1px;
                font-size: 13px; font-weight: 700; }}
            QPushButton#releaseTaskCard:hover {{ color: {accent}; background: {hover}; }}
            QLabel#releaseTaskDescription {{ color: {muted}; font-size: 12px; background: transparent; }}
            /* Approved Hazır EXE Yayınla: compact four-step flow and consistent sections. */
            QWidget#releaseArtifactPage {{ background: transparent; }}
            QFrame#releaseArtifactStepsPanel, QFrame#releaseArtifactInspectionCard {{
                background: {surface}; border: 1px solid {border}; border-radius: 10px;
            }}
            QLabel#releaseArtifactStepDot {{ background: {sidebar}; color: {muted};
                border: 1px solid {border}; border-radius: 16px; font-weight: 700; }}
            QLabel#releaseArtifactStepDot[activeStep="true"] {{ background: {accent};
                border-color: {accent}; color: white; }}
            QLabel#releaseArtifactStepDot[verifiedStep="true"] {{ background: #14866b;
                border-color: #14866b; color: white; }}
            QLabel#releaseArtifactStepCaption {{ color: {foreground}; background: transparent;
                font-size: 12px; font-weight: 600; }}
            QFrame#releaseArtifactStepConnector {{ background: {border}; border: none; }}
            QLabel#releaseArtifactIntro, QLabel#releaseArtifactNotice,
            QLabel#releaseArtifactTarget {{ color: {muted}; background: transparent; font-size: 12px; }}
            QLabel#releaseArtifactSectionHeading {{ color: {foreground}; background: transparent;
                font-weight: 700; font-size: 13px; }}
            QPushButton#releaseArtifactPrimaryButton {{ background: {accent}; color: white;
                border: 1px solid {accent}; border-radius: 8px; font-weight: 700; }}
            QPushButton#releaseArtifactPrimaryButton:hover:enabled {{ background: {button_hover};
                color: {foreground}; }}
            QPushButton#releaseArtifactActionButton, QPushButton#releaseArtifactBrowse {{
                background: {surface}; color: {foreground}; border: 1px solid {border};
                border-radius: 8px; font-weight: 600; }}
            QPushButton#releaseArtifactActionButton:hover:enabled,
            QPushButton#releaseArtifactBrowse:hover:enabled {{ background: {hover}; }}
            QFrame#releaseTaskCompactHeader {{ background: transparent; border: none; border-bottom: 1px solid {border}; }}
            QLabel#releaseTaskHeading {{ font-size: 17px; font-weight: 700; background: transparent; }}
            QLabel#releaseTaskSubheading {{ color: {muted}; font-size: 12px; background: transparent; }}
            QPushButton#releaseReturnButton {{ background: {surface}; color: {foreground};
                border: 1px solid {border}; border-radius: 8px; padding: 6px 13px; }}
            QPushButton#releaseReturnButton:hover {{ background: {hover}; }}
            QPushButton#expertStageCard {{ padding: 0; background: {bg};
                border: 1px solid {border}; border-radius: 11px; }}
            QPushButton#expertStageCard:hover, QPushButton#expertStageCard:focus {{
                background: {hover}; border-color: {'#80baff' if dark else accent}; }}
            QPushButton#expertStageCard:pressed {{ background: {button_press}; }}
            QLabel#expertChooserCardTitle {{ background: transparent; font-size: 15px; font-weight: 650; }}
            QLabel#expertChooserCardDescription {{ background: transparent; color: {muted}; font-size: 12px; }}
            QLabel#expertChooserArrow {{ background: transparent; color: {muted}; font-size: 22px; }}
            QLabel#expertChooserStart {{ background: #f6c257; color: #20252d;
                padding: 8px 12px; border-radius: 8px; font-size: 12px; font-weight: 650; }}
            QPushButton#expertStageProgressDot {{ qproperty-iconSize: 0px 0px; font-size: 13px; border-radius: 21px; border: 1px solid {border};
                background: {surface}; color: {muted}; padding: 0px; font-weight: 600; }}
            QPushButton#expertStageProgressDot[currentStageDot="true"] {{ background: {accent};
                border-color: {accent}; color: white; }}
            QFrame#expertStageProgressConnector {{ background: {border}; border: none; }}
            QFrame#expertStageProgressConnector[completedConnector="true"] {{ background: #27AE6C; }}
            QPushButton#expertStageProgressDot[completedStageDot="true"] {{
                background: #229F61; border-color: #229F61; color: white; }}
            QPushButton#expertStageProgressDot[runningStageDot="true"] {{
                background: #EAB308; border-color: #CA8A04; color: #17202D; }}
            QPushButton#expertStageProgressDot[failedStageDot="true"] {{
                background: #DC2626; border-color: #B91C1C; color: white; }}
            QLabel#expertStageProgressCaption[completedStageCaption="true"] {{ color: {'#38D88B' if dark else '#116B43'}; }}
            QLabel#expertStageProgressCaption[runningStageCaption="true"] {{ color: {'#FACC15' if dark else '#92400E'}; font-weight: 700; }}
            QLabel#expertStageProgressCaption[failedStageCaption="true"] {{ color: {'#F87171' if dark else '#B91C1C'}; font-weight: 700; }}
            QWidget#expertStageProgressItem {{ background: transparent; border: none; }}
            QLabel#expertStageProgressCaption {{ background: transparent; color: {muted};
                font-size: 12px; font-weight: 500; padding: 0; }}
            QLabel#expertStageProgressCaption[currentStageCaption="true"] {{
                color: {foreground}; font-weight: 700; }}
            QFrame#expertSourceProgressDivider {{ background: {border}; border: none; }}
            QFrame#expertSourceIdentityDivider {{ background: #637A9A; border: none; }}
            QFrame#expertSourceIdentityCard {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
            QFrame#automaticLocalProfileCard {{ background: {surface}; border: 1px solid {border}; border-radius: 10px; }}
            QFrame#automaticLocalProfileCard QWidget {{ background: transparent; }}
            QFrame#automaticLocalProfileCard QLabel#automaticLocalFactTitle {{ color: {muted}; }}
            QLabel#expertSourceFieldsHeading {{ font-size: 12px; font-weight: 700; color: {muted}; }}
            QLabel#expertStageHeadingIcon {{ background: transparent; }}
            QLabel#expertStageSubtitle {{ margin: 0px; padding: 0px; }}
            QPushButton#expertSourceReturn {{ padding: 0px 14px;
                background: {surface}; border: 1px solid {border}; border-radius: 9px; font-weight: 600; }}
            /* Progression is amber, while active choices remain blue across the app. */
            QPushButton#expertSourceNext {{ background: #E6AD36;
                color: #17202D; border: 1px solid #D39A29; border-radius: 9px; font-weight: 700; padding: 0px; }}
            QPushButton#expertSourceNext:hover {{ background: #F3C158;
                color: #17202D; border-color: #E6AD36; }}
            QPushButton#expertSourceNext:pressed {{ background: #CD9227;
                color: #17202D; border-color: #B97D1B; }}
            QPushButton#expertSourceNext:disabled {{ background: {surface};
                color: {muted}; border-color: {border}; }}
            QLabel#expertSourceReadyBadge {{ color: {muted}; font-size: 11px;
                border: 1px solid {border}; border-radius: 9px; padding: 3px 8px; }}
            QLabel#expertSourceReadyBadge[sourceSelected="true"] {{ color: {'#38D88B' if dark else '#0F5C39'};
                border-color: {'#27734B' if dark else '#1E7A4D'}; background: {'#143328' if dark else '#DCF5E6'}; }}
            QLabel#expertSourceTechnicalMetadata {{ color: {muted}; font-size: 11px;
                border-left: 1px solid {border}; padding: 0 0 0 12px; }}
            QLabel#expertSourceStatusTitle {{ font-size: 16px; font-weight: 700; color: {foreground}; }}
            QLabel#expertSourceStatusDetail {{ font-size: 11px; font-weight: 400; color: {muted}; }}
            QLabel#expertSourceDropHint {{ color: {muted}; font-size: 12px; }}
            QWidget#expertStageContextForm {{ background: transparent; border: none; }}
            QLabel#expertStageContextValue {{ background: {sidebar}; border: 1px solid {border};
                border-radius: 8px; padding: 0px 12px; color: {foreground}; font-size: 13px; }}
            QPushButton#expertSourcePrimaryAction {{ min-height: 44px; max-height: 44px; background: {accent}; color: white; border: 1px solid {accent}; border-radius: 9px; font-weight: 700; }}
            QPushButton#expertSourcePrimaryAction:hover {{ background: {hover}; color: {foreground}; }}
            QLabel#expertSourceFieldLabel {{ font-size: 14px; font-weight: 600; }}
            /* Fixed-size source fields must not be shrunk by a QSS min-height override. */
            QComboBox#expertSourceApplicationChoice, QLineEdit#expertSourceRepository, QLineEdit#expertSourceDropField {{ padding-top: 0px; padding-bottom: 0px; }}
            QFrame#expertStageStatusCard {{ min-height: 58px; }}
            QWidget#expertPrimaryActions QPushButton#actionButton {{ min-height: 44px; }}
            QPushButton#expertAdvancedToggle {{ min-height: 44px; font-weight: 600; }}
            QPushButton#expertSourceAdvancedInline {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 8px; font-weight: 600; padding: 0px; }}
            QPushButton#expertSourceAdvancedInline:hover {{ background: {button_hover}; }}
            QFrame#expertSourceAnalysisPanel {{ background: {surface}; border: 1px solid {accent};
                border-radius: 9px; }}
            QWidget#expertSourceAnalysisBody, QWidget#expertSourceAnalysisGroupContainer {{
                background: transparent; border: none; }}
            QLabel#expertSourceAnalysisDisclaimer {{ color: {muted}; font-size: 11px; }}
            QLabel#expertAnalysisEvidenceHeading {{ color: {foreground}; font-size: 12px; font-weight: 700; }}
            QPushButton#expertSourceAnalysisToggle {{
                background: {surface}; color: {foreground}; border: none;
                border-radius: 7px; padding: 0px 12px; text-align: left;
                font-size: 12px; font-weight: 700; }}
            QPushButton#expertSourceAnalysisToggle:hover {{ background: {button_hover}; }}
            QDialog#expertSourceAnalysisDialog, QDialog#expertAnalysisEvidenceDetail {{
                background: {bg}; color: {foreground}; }}
            QLabel#expertAnalysisDialogSummary {{ font-size: 15px; font-weight: 700; }}
            QPushButton#expertAnalysisGroupButton {{
                text-align: left; padding: 2px 9px; color: {foreground};
                background: {surface}; border: 1px solid {border};
                border-radius: 7px; font-size: 11px; }}
            QPushButton#expertAnalysisGroupButton[evidenceStatus="observed"] {{ border-left: 3px solid #2CB17E; }}
            QPushButton#expertAnalysisGroupButton:hover {{
                background: {button_hover}; border: 1px solid {accent}; }}
            QTextEdit#expertAnalysisEvidenceText {{
                background: {surface}; border: 1px solid {border};
                border-radius: 8px; color: {foreground}; padding: 8px; }}
            QFrame#expertAdvancedToolGroup {{ background: transparent; border: 1px solid {border}; border-radius: 9px; }}
            QWidget#expertAdvancedGroupHeader {{ background: {surface}; border-radius: 9px; }}
            QPushButton#expertAdvancedGroupDisclosure {{ min-height: 44px; max-height: 44px;
                text-align: left; padding: 8px 14px; background: {surface}; color: {foreground};
                border: none; border-radius: 9px; font-weight: 600; }}
            QPushButton#expertAdvancedGroupDisclosure:hover {{ background: {button_hover}; }}
            QLabel#expertAdvancedGroupDescription {{ color: {muted}; font-size: 11px; padding: 0px 3px; }}
            QFrame#expertSourceToolGroup {{ background: transparent; border: 1px solid {border}; border-radius: 9px; }}
            QPushButton#expertSourceToolDisclosure {{ min-height: 42px; text-align: left; padding: 8px 14px; background: {surface}; color: {foreground}; border: none; border-radius: 9px; font-weight: 600; }}
            QPushButton#expertSourceToolDisclosure:hover {{ background: {button_hover}; }}
            QWidget#expertSourceToolHeader {{ background: {surface}; border-radius: 9px; }}
            QLabel#expertSourceToolDescription {{ color: {muted}; font-size: 11px; padding: 0px 3px; }}
            QComboBox#expertSourceApplicationChoice {{ padding: 0px 10px; }}
            QPushButton#expertSourceBrowse {{ padding: 0px 8px; }}
            QLabel#expertSourceOriginalIcon {{ background: transparent; }}
            QFrame#expertStageStatusCard, QFrame#expertStageGuidance {{ background: {surface};
                border: 1px solid {border}; border-radius: 9px; }}
            QLabel#expertStageSubtitle, QLabel#expertStageStatus {{ color: {muted}; font-size: 12px; }}
            QLabel#expertStageGuidanceTitle {{ font-weight: 600; }}
            QPushButton#expertGuidanceDisclosure, QPushButton#expertAdvancedToggle {{ text-align: left;
                padding: 7px 10px; border: 1px solid {border}; border-radius: 7px; background: {sidebar}; }}
            QWidget#stageContent {{ background: transparent; }}
            QScrollArea#stagePageScroll > QWidget > QWidget {{ background: transparent; }}
            QScrollArea#stagePageScroll {{ background: transparent; border: none; }}
            QScrollArea#sidebarScroll {{ background: transparent; border: none; }}
            QWidget#sidebarNavigation {{ background: transparent; }}
            QLabel {{ background: transparent; border: none; }}
            QCheckBox {{ background: transparent; border: none; spacing: 10px; padding: 6px 4px; }}
            QCheckBox::indicator {{ width: 18px; height: 18px; border: 1px solid {muted}; border-radius: 4px; background: {surface}; }}
            QCheckBox::indicator:unchecked:hover {{ border-color: {accent}; background: {hover}; }}
            QCheckBox::indicator:checked {{ border: 1px solid {accent}; background: {accent}; image: url("{check_icon}"); }}
            QCheckBox::indicator:disabled {{ border-color: {border}; background: {bg}; }}
            QCheckBox:disabled {{ color: {muted}; }}
            QLabel#packageBuildInfo, QLabel#packageSelectionInfo, QLabel#packageReadinessSummary {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 7px; padding: 8px; }}
            QLabel#installPathHint {{ background: {hover}; color: {muted}; border: 1px solid {border}; border-radius: 8px; padding: 12px 14px; }}
            QLabel#buildCapabilityHint {{ background: transparent; color: {muted}; padding: 3px 2px 8px 2px; }}
            QLabel#heading {{ font-size: 25px; font-weight: 700; }}
            QPushButton#themeToggleButton {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 9px; font-size: 21px; font-weight: 600; padding: 0px; }}
            QPushButton#themeToggleButton:hover {{ background: {button_hover}; }}
            QLabel#pageTitle {{ font-size: 20px; font-weight: 700; }}
            QLabel#sectionHeadingIcon {{ background: transparent; border: none; }}
            QLabel#dashboardSubtitle {{ color: {muted}; font-size: 12px; padding: 0px 0px 3px 0px; }}
            QGroupBox#dashboardSection {{ font-size: 14px; font-weight: 700; border: 1px solid {border}; border-radius: 10px; margin-top: 11px; padding: 10px 12px 10px 12px; background: {surface}; }}
            QGroupBox#dashboardSection::title {{ subcontrol-origin: margin; subcontrol-position: top left; left: 12px; padding: 0 6px; color: {foreground}; }}
            QLabel#subtitle {{ color: {muted}; font-size: 12px; }}
            QLabel#sectionEyebrow {{ color: {muted}; font-size: 11px; font-weight: 700; padding: 4px 8px; }}
            QLabel#environmentBadge {{ color: {accent}; font-size: 11px; font-weight: 700; padding: 9px 14px; background: {surface}; border: 1px solid {border}; border-radius: 9px; }}
            QLineEdit, QComboBox, QPlainTextEdit {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 7px; padding: 8px; selection-background-color: {accent}; }}
            QMenu {{ background: {surface}; color: {foreground}; border: 1px solid {border}; padding: 4px; }}
            QMenu::item {{ padding: 7px 12px; }}
            QMenu::item:selected {{ background: {accent}; color: white; }}
            QComboBox {{ combobox-popup: 0; }}
            QComboBoxPrivateContainer {{ background: {surface}; border: 1px solid {border}; }}
            QComboBox QAbstractItemView, QListView {{ background-color: {surface}; color: {foreground}; border: 1px solid {border}; selection-background-color: {accent}; selection-color: white; outline: none; }}
            QListView::item:selected {{ background: {accent}; color: white; }}
            QListView::item:disabled {{ color: {muted}; }}
            QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: top right; width: 28px; border: 0; border-top-right-radius: 7px; border-bottom-right-radius: 7px; background: {hover}; }}
            QComboBox::drop-down:hover {{ background: {border}; }}
            QComboBox::down-arrow {{ image: url("{combo_arrow}"); width: 13px; height: 9px; }}
            /* Consistent 32px dropdown target and 13x9 chevron in every form. */
            QComboBox#expertSourceApplicationChoice::drop-down {{
                subcontrol-origin: padding; subcontrol-position: top right;
                width: 28px; border: 0; background: {hover};
                border-top-right-radius: 7px; border-bottom-right-radius: 7px;
            }}
            QComboBox#expertSourceApplicationChoice::down-arrow {{
                image: url("{combo_arrow}"); width: 13px; height: 9px;
            }}
            QComboBox QAbstractItemView::item {{ min-height: 30px; padding: 5px 8px; }}
            QComboBox QAbstractItemView::item:disabled {{ color: {muted}; }}
            QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {accent}; }}
            QPushButton, QToolButton {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 7px; font-weight: 600; padding: 10px 14px; }}
            QPushButton:hover:enabled, QToolButton:hover:enabled {{ background: {button_hover}; }}
            QPushButton:pressed:enabled, QToolButton:pressed:enabled {{ background: {button_press}; }}
            QPushButton:disabled, QToolButton:disabled {{ background: {bg}; color: {muted}; }}
            QPushButton#logStopButton {{ color: {'#ff9ca6' if dark else '#a72132'}; border: 1px solid {'#864457' if dark else '#efbdc5'}; padding: 6px 10px; font-size: 12px; }}
            QPushButton#logUtilityButton, QPushButton#logPauseButton, QPushButton#logToggleButton, QPushButton#journalRevealButton {{ padding: 4px 10px; font-size: 12px; }}
            QPushButton#workflowModeButton {{ padding: 8px 10px; }}
            QPushButton#workflowModeButton:checked:enabled {{ background: {accent}; color: white; border: 1px solid {accent}; }}
            QPushButton#workflowModeButton:!checked {{ background: {surface}; color: {foreground}; border: 1px solid {border}; }}
            QLabel#automaticSectionHeading {{ color: {foreground}; font-size: 13px; font-weight: 700; padding: 7px 0 2px 0; }}
            QLabel#releaseFieldCaption {{ color: {foreground}; font-size: 12px; font-weight: 600; min-width: 74px; }}
            QLabel#releaseSelectionSummary {{ color: {muted}; font-size: 12px; padding: 6px 10px; background: {surface}; border: 1px solid {border}; border-radius: 7px; }}
            QPushButton#releaseQuickTab {{ background: {surface}; color: {foreground}; padding: 9px 10px; border: 1px solid {border}; border-radius: 7px; font-weight: 600; }}
            QPushButton#releaseQuickTab:hover {{ background: {button_hover}; border-color: {accent}; }}
            QPushButton#automaticPrimaryAction {{ background: {accent}; color: white; border: 1px solid {accent}; border-radius: 8px; padding: 12px 14px; text-align: left; font-weight: 700; }}
            QPushButton#automaticPrimaryAction:hover:enabled {{ background: {button_hover}; border-color: {accent}; color: {foreground}; }}
            QPushButton#automaticPrimaryAction:disabled {{ background: {surface}; color: {muted}; border-color: {border}; }}
            QLabel#automaticAppName {{ color: {foreground}; font-size: 15px; font-weight: 700; }}
            QPushButton#automaticActionCard {{ background: {surface}; color: {foreground}; border: 1px solid {border}; border-radius: 8px; text-align: left; padding: 11px 12px; }}
            QPushButton#automaticActionCard:hover:enabled {{ background: {button_hover}; }}
            QPushButton#automaticActionCard:disabled {{ background: {bg}; color: {muted}; border-color: {border}; }}
            QFrame#operationJournal {{ background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
            QFrame#automaticProgressPanel, QPlainTextEdit#operationJournalText {{ background: {surface}; border: none; }}
            QFrame#journalStagePanel {{ background: {bg}; border: 1px solid {border}; border-radius: 8px; }}
            QLabel#journalStageHeading {{ color: {foreground}; font-size: 10px; font-weight: 700; padding: 0px 4px; }}
            QLabel#journalStageRow {{ color: {muted}; font-family: 'Segoe UI'; font-size: 12px; padding: 0px; border: none; border-radius: 4px; margin: 0; }}
            QLabel#journalStageRow[stageStatus='Tamamlandı'] {{ background: transparent; color: {'#79df9b' if dark else '#157347'}; font-weight: 650; }}
            QLabel#journalStageRow[stageStatus='Çalışıyor'] {{ background: {'#203954' if dark else '#dcecfb'}; border-color: {'#2f567c' if dark else '#b7d2ef'}; color: {'#ffd66e' if dark else '#986300'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Başarısız'] {{ background: {'#492a35' if dark else '#fde9e9'}; border-color: {'#70404e' if dark else '#f4c4cb'}; color: {'#ff9ca6' if dark else '#a72132'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Durduruldu'] {{ background: {'#3d3422' if dark else '#fff2db'}; border-color: {'#5d4d31' if dark else '#edd7a6'}; color: {'#ffd48a' if dark else '#8a5a12'}; font-weight: 700; }}
            QLabel#journalStageRow[stageStatus='Bekliyor'] {{ background: transparent; color: {muted}; }}
            QLabel#progressEstimateHint {{ color: {muted}; font-size: 11px; font-weight: 400; }}
            QLabel#journalStageRow[stageStatus='Atlandı'] {{ background: {'#171d28' if dark else '#f5f6f8'}; border-color: {border}; color: {muted}; }}
            QLabel#automaticProgressTitle {{ color: {foreground}; font-weight: 700; padding: 2px 4px; }}
            QLabel#automaticProgressRow {{ color: {muted}; padding: 1px 4px; font-size: 11px; }}
            QLabel#operationProgressApp {{ color: {foreground}; font-size: 13px; font-weight: 700; }}
            QLabel#operationProgressCount {{ color: {muted}; font-size: 11px; font-weight: 600; min-width: 110px; }}
            QLabel#operationProgressStatus {{ color: {foreground}; font-size: 15px; font-weight: 600; min-width: 52px; }}
            QLabel#progressPhaseTitle {{ color: {foreground}; font-size: 13px; font-weight: 400; }}
            QLabel#operationProgressStatus[progressState='failed'] {{ color: {'#ff8294' if dark else '#bb263d'}; }}
            QLabel#operationProgressStatus[progressState='finished'] {{ color: {'#4adea4' if dark else '#15764e'}; }}
            QLabel#operationProgressStatus[statusBadge='true'] {{ font-size: 12px; font-weight: 500; padding: 4px 10px 4px 26px; border-radius: 7px; background: {hover}; }}
            QLabel#operationProgressStatus[statusBadge='true'][progressState='cancelled'], QLabel#operationProgressStatus[statusBadge='true'][progressState='waiting'] {{ color: {'#edc571' if dark else '#865a10'}; background: {'#302b20' if dark else '#fff3d8'}; }}
            QProgressBar#operationProgress {{ background: {bg}; border: none; border-radius: 4px; min-height: 8px; max-height: 8px; text-align: center; }}
            QProgressBar#operationProgress::chunk {{ background: {accent}; border-radius: 4px; }}
            QProgressBar#operationProgress[progressState='failed']::chunk {{ background: {'#c94156' if dark else '#dc3545'}; }}
            QProgressBar#operationProgress[progressState='finished']::chunk {{ background: {'#2bc48a' if dark else '#188b60'}; }}
            QPlainTextEdit#operationResultDescription {{ background: {surface}; color: {foreground}; border: none; padding: 2px; font-family: "Segoe UI"; font-size: 13px; }}
            QFrame#modeSwitch {{ background: transparent; border: none; }}
            QPushButton#stageHeader {{ text-align: left; padding: 12px 10px; background: {surface}; color: {foreground}; border-radius: 8px; border: 1px solid {border}; font-weight: 600; }}
            QPushButton#stageHeader:hover {{ color: {foreground}; background: {button_hover}; }}
            QPushButton#stageHeader:checked {{ color: white; background: {accent}; border: 1px solid {accent}; border-left: 5px solid {accent}; font-weight: 700; padding-left: 8px; }}
            QPushButton#stageHeader:checked:hover {{ background: {accent}; }}
            QPlainTextEdit {{ font-family: "Cascadia Mono", Consolas, monospace; font-size: 12px; }}
            QScrollBar:horizontal {{ height: 8px; background: transparent; border: none; }}
            QScrollBar::handle:horizontal {{ background: {border}; border: none; border-radius: 4px; min-width: 30px; }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; border: none; }}
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
            QScrollBar:vertical {{ width: 8px; background: transparent; }}
            QScrollBar::handle:vertical {{ background: {border}; border-radius: 4px; min-height: 30px; }}
            QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
        '''
