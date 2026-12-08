const phasePanel = document.getElementById('phasePanel');
const phaseTitle = document.getElementById('phaseTitle');
const phaseContent = document.getElementById('phaseContent');
const phaseMessage = document.getElementById('phaseMessage');

async function openPhase(stream, phase) {
    phasePanel.hidden = false;
    phaseTitle.textContent = `${stream} / ${phase}`;
    phaseContent.textContent = 'Chargement…';
    phaseMessage.hidden = true;

    phasePanel.scrollIntoView({ behavior: 'smooth', block: 'start' });

    try {
        const url = new URL('api.php', window.location.href);
        url.searchParams.set('action', 'phase');
        url.searchParams.set('stream', stream);
        url.searchParams.set('phase', phase);

        const response = await fetch(url);
        const result = await response.json();

        if (!response.ok || !result.success) {
            throw new Error(result.error || 'Impossible de lire la phase.');
        }

        phaseContent.textContent = JSON.stringify(result.data, null, 2);
    } catch (error) {
        phaseContent.textContent = '';
        phaseMessage.textContent = error.message;
        phaseMessage.hidden = false;
    }
}

document.querySelectorAll('.phase-button').forEach(button => {
    button.addEventListener('click', () => {
        openPhase(button.dataset.stream, button.dataset.phase);
    });
});

document.getElementById('closePhase').addEventListener('click', () => {
    phasePanel.hidden = true;
});

document.getElementById('refreshButton').addEventListener('click', () => {
    window.location.reload();
});
