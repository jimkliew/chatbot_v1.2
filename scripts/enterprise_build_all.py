#!/usr/bin/env python3
"""
Enterprise Multi-Persona Builder
Automated script to process all SRT files and create personas at scale
"""

import os
import sys
import yaml
import click
from pathlib import Path
from typing import Dict, List
import time
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TimeElapsedColumn
from rich.table import Table

# Add project root to path
sys.path.append(str(Path(__file__).parent.parent))

from core.config_manager import ConfigManager
from core.persona_manager import PersonaManager

console = Console()

@click.command()
@click.option('--config', default='config/system_config.yaml', help='System configuration file')
@click.option('--data-dir', default='data', help='Directory containing SRT files')
@click.option('--max-workers', default=4, help='Maximum concurrent workers')
@click.option('--dry-run', is_flag=True, help='Show what would be processed without doing it')
@click.option('--force', is_flag=True, help='Force reprocessing of existing personas')
def main(config: str, data_dir: str, max_workers: int, dry_run: bool, force: bool):
    """Build all personas from SRT files"""
    
    console.print(f"[bold blue]Enterprise Multi-Persona Builder[/bold blue]")
    console.print(f"Configuration: {config}")
    console.print(f"Data directory: {data_dir}")
    console.print(f"Max workers: {max_workers}")
    console.print(f"Dry run: {dry_run}")
    console.print(f"Force: {force}")
    console.print()
    
    # Initialize system
    config_manager = ConfigManager(config)
    persona_manager = PersonaManager(config_manager)
    
    # Find SRT files
    srt_files = find_srt_files(data_dir)
    
    if not srt_files:
        console.print("[red]No SRT files found![/red]")
        return
    
    # Display files to be processed
    table = Table(title="SRT Files Found")
    table.add_column("Persona ID", style="cyan")
    table.add_column("File Path", style="green")
    table.add_column("Size", style="yellow")
    table.add_column("Status", style="magenta")
    
    for persona_id, file_path in srt_files.items():
        file_size = Path(file_path).stat().st_size / 1024  # KB
        status = "New" if persona_id not in persona_manager.personas else "Exists"
        table.add_row(persona_id, file_path, f"{file_size:.1f} KB", status)
    
    console.print(table)
    console.print()
    
    if dry_run:
        console.print("[yellow]Dry run mode - no processing will occur[/yellow]")
        return
    
    # Confirm processing
    if not click.confirm(f"Process {len(srt_files)} SRT files?"):
        console.print("[yellow]Processing cancelled[/yellow]")
        return
    
    # Process files
    start_time = time.time()
    
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        TimeElapsedColumn(),
        console=console
    ) as progress:
        
        task = progress.add_task("Processing personas...", total=len(srt_files))
        
        # Filter files to process
        files_to_process = {}
        for persona_id, file_path in srt_files.items():
            if force or persona_id not in persona_manager.personas:
                files_to_process[persona_id] = file_path
        
        if not files_to_process:
            console.print("[green]All personas already exist! Use --force to reprocess.[/green]")
            return
        
        # Process in batches
        results = persona_manager.batch_add_personas(files_to_process, max_workers)
        
        for persona_id, success in results.items():
            if success:
                progress.advance(task)
                console.print(f"[green]✅ {persona_id}[/green]")
            else:
                console.print(f"[red]❌ {persona_id}[/red]")
    
    # Display results
    total_time = time.time() - start_time
    successful = sum(1 for success in results.values() if success)
    failed = len(results) - successful
    
    console.print()
    console.print("[bold]Processing Complete[/bold]")
    console.print(f"Total time: {total_time:.2f}s")
    console.print(f"Successful: {successful}")
    console.print(f"Failed: {failed}")
    
    # Display system stats
    stats = persona_manager.get_persona_stats()
    console.print()
    console.print("[bold]System Statistics[/bold]")
    console.print(f"Total personas: {stats['total_personas']}")
    console.print(f"Active personas: {stats['active_personas']}")
    console.print(f"Total chunks: {stats['total_chunks']}")
    console.print(f"Total tokens used: {stats['total_tokens_used']}")
    console.print(f"Average processing time: {stats['average_processing_time']:.2f}s")

def find_srt_files(data_dir: str) -> Dict[str, str]:
    """Find all SRT files and generate persona IDs"""
    srt_files = {}
    data_path = Path(data_dir)
    
    if not data_path.exists():
        return srt_files
    
    for srt_file in data_path.glob("*.srt"):
        # Generate persona ID from filename
        persona_id = srt_file.stem.lower().replace(" ", "_").replace("-", "_")
        srt_files[persona_id] = str(srt_file)
    
    return srt_files

if __name__ == "__main__":
    main() 