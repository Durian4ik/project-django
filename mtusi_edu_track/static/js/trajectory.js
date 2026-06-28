document.addEventListener('DOMContentLoaded', function() {
    // Добавление электива в траекторию
    document.querySelectorAll('.add-elective').forEach(button => {
        button.addEventListener('click', function() {
            const disciplineId = this.dataset.disciplineId;
            const semester = this.dataset.semester;

            // Анимация
            this.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i>Добавление...';
            this.disabled = true;

            fetch('/api/trajectory/add/', {
                method: 'POST',
                headers: {
                    'Content-Type': 'application/json',
                    'X-CSRFToken': getCookie('csrftoken')
                },
                body: JSON.stringify({
                    discipline_id: disciplineId,
                    semester: semester
                })
            })
            .then(response => response.json())
            .then(data => {
                if (data.success) {
                    this.innerHTML = '<i class="fas fa-check me-1"></i>Добавлено';
                    this.classList.remove('btn-mtusi');
                    this.classList.add('btn-success');

                    // Обновляем сводку
                    updateSummary(data.summary);

                    // Показываем уведомление
                    showToast('Дисциплина добавлена в траекторию', 'success');
                } else {
                    this.innerHTML = '<i class="fas fa-plus me-1"></i>Добавить';
                    this.disabled = false;
                    showToast(data.error || 'Ошибка при добавлении', 'danger');
                }
            })
            .catch(error => {
                this.innerHTML = '<i class="fas fa-plus me-1"></i>Добавить';
                this.disabled = false;
                showToast('Ошибка соединения', 'danger');
            });
        });
    });

    // Удаление дисциплины из траектории
    document.querySelectorAll('.remove-discipline').forEach(button => {
        button.addEventListener('click', function() {
            if (confirm('Удалить эту дисциплину из траектории?')) {
                const trajectoryId = this.dataset.trajectoryId;

                fetch(`/api/trajectory/${trajectoryId}/remove/`, {
                    method: 'DELETE',
                    headers: {
                        'X-CSRFToken': getCookie('csrftoken')
                    }
                })
                .then(response => response.json())
                .then(data => {
                    if (data.success) {
                        this.closest('tr').remove();
                        showToast('Дисциплина удалена', 'info');
                        updateSummary(data.summary);
                    }
                });
            }
        });
    });

    // Поиск дисциплин
    const searchInput = document.getElementById('searchDiscipline');
    if (searchInput) {
        searchInput.addEventListener('input', function() {
            const query = this.value.toLowerCase();
            document.querySelectorAll('.discipline-card').forEach(card => {
                const title = card.querySelector('.card-title').textContent.toLowerCase();
                card.style.display = title.includes(query) ? '' : 'none';
            });
        });
    }
});

function updateSummary(summary) {
    const panel = document.getElementById('summaryPanel');
    if (panel && summary) {
        let html = '';
        summary.forEach(sem => {
            html += `
                <div class="mb-3">
                    <h6>Семестр ${sem.number}</h6>
                    <div class="progress mb-2" style="height: 6px;">
                        <div class="progress-bar-mtusi" style="width: ${sem.load_percent}%"></div>
                    </div>
                    <small class="text-muted">${sem.current_credits} / ${sem.max_credits} ЗЕТ</small>
                </div>
            `;
        });
        panel.innerHTML = html;
    }
}

function showToast(message, type) {
    // Создаем toast-уведомление
    const toast = document.createElement('div');
    toast.className = `alert alert-${type} position-fixed top-0 end-0 m-3`;
    toast.style.zIndex = '9999';
    toast.textContent = message;
    document.body.appendChild(toast);

    setTimeout(() => {
        toast.remove();
    }, 3000);
}

function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}